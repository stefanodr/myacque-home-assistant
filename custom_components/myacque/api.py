"""Client for the MyAcque Browser Bridge.

The customer portal (my.acque.net) protects its login with an invisible
reCAPTCHA, which only a real browser can handle. The "MyAcque Browser
Bridge" Home Assistant app therefore signs in with a real Chromium on the
official login page, reads the data and signs out again. This module talks
to that app:

* ``GET /health``    checks that the app is reachable and the token is right;
* ``POST /refresh``  signs in with the given credentials and returns the data.

The integration is strictly read-only.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import aiohttp

from .const import HEALTH_TIMEOUT, REFRESH_TIMEOUT, USER_AGENT

_LOGGER = logging.getLogger(__name__)


class AcqueError(Exception):
    """Base error."""


class AcqueConnectionError(AcqueError):
    """The bridge could not be reached."""


class AcqueBridgeTokenError(AcqueError):
    """The bridge rejected the API token."""


class AcqueAuthError(AcqueError):
    """The portal rejected the e-mail or password."""


class AcqueCaptchaError(AcqueError):
    """The portal login asked for a CAPTCHA the browser could not pass."""


class AcqueLoginError(AcqueError):
    """The login did not complete and the cause is unknown."""


class AcqueApiError(AcqueError):
    """Unexpected answer from the bridge or the portal."""


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------


@dataclass(slots=True, frozen=True)
class Contract:
    """A supply contract of the customer."""

    contract_pk: str
    contract_id: str
    contract_number: str
    alias: str
    status: str
    category: str
    fare: str
    company: str
    utility: str

    @property
    def title(self) -> str:
        """Human friendly name."""
        return self.alias or self.contract_number or self.contract_id


@dataclass(slots=True, frozen=True)
class Balance:
    """Payment situation."""

    balance: float
    expired: float
    non_expired: float


@dataclass(slots=True, frozen=True)
class Invoice:
    """A single invoice or credit note."""

    number: str
    total: float
    residual: float
    status: str
    doc_type: str
    issue_date: date | None
    due_date: date | None
    payable: bool


@dataclass(slots=True, frozen=True)
class Reading:
    """A meter reading (actual or estimated)."""

    day: date
    value: float
    kind: str
    unit: str


@dataclass(slots=True)
class ContractData:
    """Everything known about one contract."""

    contract: Contract
    balance: Balance | None = None
    invoices: list[Invoice] = field(default_factory=list)
    readings: list[Reading] = field(default_factory=list)
    meter_serial: str | None = None

    @property
    def last_invoice(self) -> Invoice | None:
        """Most recently issued invoice."""
        dated = [i for i in self.invoices if i.issue_date]
        return max(dated, key=lambda i: i.issue_date) if dated else None

    @property
    def unpaid_invoices(self) -> list[Invoice]:
        """Invoices with a residual amount still to pay."""
        return [i for i in self.invoices if i.residual > 0]

    @property
    def last_reading(self) -> Reading | None:
        """Most recent reading of any kind."""
        return max(self.readings, key=lambda r: r.day) if self.readings else None

    @property
    def last_actual_reading(self) -> Reading | None:
        """Most recent reading taken by an operator or self-reading."""
        actual = [r for r in self.readings if r.kind == "LETTURA_REALE"]
        return max(actual, key=lambda r: r.day) if actual else None


@dataclass(slots=True, frozen=True)
class Document:
    """The PDF of an invoice, as delivered by the bridge."""

    invoice_number: str
    data: bytes


def safe_name(value: str) -> str:
    """File-system safe name (same rule as the bridge)."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(value))


@dataclass(slots=True)
class AcqueData:
    """Coordinator payload."""

    contracts: dict[str, ContractData]
    # New invoice PDFs by contract; consumed (saved to disk) by the coordinator.
    documents: dict[str, list[Document]] = field(default_factory=dict)


# --------------------------------------------------------------------------
# Parsing helpers (pure functions, unit-tested)
# --------------------------------------------------------------------------


def _to_float(value: Any, default: float | None = 0.0) -> float | None:
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return default


def _parse_it_date(value: Any) -> date | None:
    try:
        return datetime.strptime(str(value), "%d/%m/%Y").date()
    except ValueError:
        return None


def _parse_iso_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def parse_contract(item: Mapping[str, Any]) -> Contract:
    """Parse one contract of the portal."""
    return Contract(
        contract_pk=str(item["contractPk"]),
        contract_id=str(item.get("contractId", "")),
        contract_number=str(item.get("contractNumber", "")),
        alias=str(item.get("alias") or ""),
        status=str(item.get("stato") or ""),
        category=str(item.get("cat") or ""),
        fare=str(item.get("fareDescription") or ""),
        company=str(item.get("azienda") or ""),
        utility=str(item.get("utility") or ""),
    )


def parse_invoices(items: Any) -> list[Invoice]:
    """Parse the invoice list."""
    invoices: list[Invoice] = []
    for item in items or []:
        if not isinstance(item, Mapping):
            continue
        invoices.append(
            Invoice(
                number=str(item.get("invoiceNumber") or ""),
                total=_to_float(item.get("total")) or 0.0,
                residual=_to_float(item.get("residualToPay")) or 0.0,
                status=str(item.get("status") or ""),
                doc_type=str(item.get("docType") or ""),
                issue_date=_parse_it_date(item.get("issueDate")),
                due_date=_parse_it_date(item.get("expiryDate")),
                payable=bool(item.get("isPayable")),
            )
        )
    return invoices


def parse_readings(items: Any) -> list[Reading]:
    """Parse the readings history, skipping malformed rows."""
    readings: list[Reading] = []
    for item in items or []:
        if not isinstance(item, Mapping):
            continue
        day = _parse_iso_date(item.get("readingDate"))
        value = _to_float(item.get("total"), None)
        if day is None or value is None:
            continue
        readings.append(
            Reading(
                day=day,
                value=value,
                kind=str(item.get("readingType") or ""),
                unit=str(item.get("unitMeasure") or "mc"),
            )
        )
    return readings


def _parse_documents(accounts: list[Any]) -> dict[str, list[Document]]:
    """Invoice PDFs returned by the bridge (optional; malformed entries are skipped)."""
    result: dict[str, list[Document]] = {}
    for account in accounts:
        if not isinstance(account, Mapping) or account.get("contract_pk") is None:
            continue
        for item in account.get("documents") or []:
            try:
                number = str(item["invoice_number"])
                data = base64.b64decode(item["data"], validate=True)
            except (KeyError, TypeError, ValueError, binascii.Error):
                continue
            if number and data.startswith(b"%PDF"):
                result.setdefault(str(account["contract_pk"]), []).append(Document(number, data))
    return result


def parse_refresh(payload: Any) -> AcqueData:
    """Parse the answer of ``POST /refresh``."""
    if not isinstance(payload, Mapping) or not isinstance(payload.get("accounts"), list):
        raise AcqueApiError("Unexpected answer from the bridge")
    contracts: dict[str, ContractData] = {}
    for account in payload["accounts"]:
        if not isinstance(account, Mapping) or account.get("contract_pk") is None:
            continue
        if "contract" not in account or "readings" not in account or "invoices" not in account:
            raise AcqueApiError(
                "The bridge is too old: update the MyAcque Browser Bridge app to 0.2.0 or newer"
            )
        contract = parse_contract(account["contract"])
        balance = None
        if account.get("balance") is not None:
            balance = Balance(
                balance=_to_float(account.get("balance")) or 0.0,
                expired=_to_float(account.get("expired_balance")) or 0.0,
                non_expired=_to_float(account.get("not_expired_balance")) or 0.0,
            )
        serial = account.get("meter_serial")
        contracts[contract.contract_pk] = ContractData(
            contract=contract,
            balance=balance,
            invoices=parse_invoices(account.get("invoices")),
            readings=parse_readings(account.get("readings")),
            meter_serial=str(serial).strip() if serial else None,
        )
    if not contracts:
        raise AcqueApiError("The bridge returned no contracts")
    return AcqueData(contracts=contracts, documents=_parse_documents(payload["accounts"]))


# --------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------


class BridgeClient:
    """Read-only client for the MyAcque Browser Bridge."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        token: str,
        email: str,
        password: str,
    ) -> None:
        """Initialize."""
        self._session = session
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
        self._email = email
        self._password = password
        self._lock = asyncio.Lock()

    async def async_health(self) -> None:
        """Check that the bridge is reachable and accepts the token."""
        await self._request("GET", "/health", timeout_s=HEALTH_TIMEOUT)

    async def async_refresh(self, known_pdfs: Collection[str] | None = None) -> AcqueData:
        """Ask the bridge to sign in, read everything and sign out.

        ``known_pdfs`` are the (safe) invoice numbers whose PDF is already saved;
        passing it asks the bridge to also download the PDFs of newer invoices.
        """
        body: dict[str, Any] = {"email": self._email, "password": self._password}
        if known_pdfs is not None:
            body["pdf_known"] = sorted(known_pdfs)
        async with self._lock:
            payload = await self._request("POST", "/refresh", timeout_s=REFRESH_TIMEOUT, json=body)
        return parse_refresh(payload)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        timeout_s: int,
        json: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._base}{path}"
        try:
            async with asyncio.timeout(timeout_s):
                async with self._session.request(
                    method, url, headers=self._headers, json=json
                ) as resp:
                    status = resp.status
                    text = await resp.text()
                    try:
                        body = await resp.json(content_type=None)
                    except ValueError:
                        body = None
        except TimeoutError as err:
            raise AcqueConnectionError(f"Timeout calling the bridge ({path})") from err
        except aiohttp.ClientError as err:
            raise AcqueConnectionError(f"Cannot reach the bridge: {err}") from err

        if status == 200:
            if body is None:
                raise AcqueApiError("The bridge answered with invalid JSON")
            return body

        detail = ""
        if isinstance(body, Mapping):
            detail = str(body.get("detail", ""))
        detail = detail or text[:200]
        if status == 401:
            raise AcqueBridgeTokenError("The bridge rejected the API token")
        if status == 403 and detail.startswith("login_rejected"):
            message = detail.partition(":")[2].strip()
            if "captcha" in message.lower():
                raise AcqueCaptchaError(message)
            raise AcqueAuthError(message or "The portal rejected the credentials")
        if status == 502 and "Gigya non ha completato" in detail:
            raise AcqueLoginError(detail)
        if status in (502, 503, 504) and not detail:
            raise AcqueConnectionError(f"The bridge answered HTTP {status}")
        raise AcqueApiError(f"The bridge answered HTTP {status}: {detail}")
