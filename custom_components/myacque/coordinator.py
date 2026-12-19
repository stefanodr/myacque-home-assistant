"""Data update coordinator for the MyAcque integration."""

from __future__ import annotations

import contextlib
import logging
from datetime import timedelta
from pathlib import Path

from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    AcqueAuthError,
    AcqueBridgeTokenError,
    AcqueCaptchaError,
    AcqueConnectionError,
    AcqueData,
    AcqueError,
    AcqueLoginError,
    BridgeClient,
    Document,
    safe_name,
)
from .const import (
    CONF_SCAN_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    EVENT_NEW_INVOICE,
    MAX_LOGIN_FAILURES,
    MEDIA_SUBDIR,
)

_LOGGER = logging.getLogger(__name__)

type AcqueConfigEntry = ConfigEntry[AcqueCoordinator]


def media_root(hass: HomeAssistant) -> Path:
    """Folder where the invoice PDFs are saved (the Home Assistant media folder)."""
    return Path(hass.config.media_dirs.get("local") or hass.config.path("media"))


def invoice_path(root: Path, contract_pk: str, number: str) -> Path | None:
    """Path of an invoice PDF, or None if the names could point outside the folder."""
    parts = (safe_name(contract_pk), safe_name(number))
    if any(not part or set(part) <= {"."} for part in parts):
        return None
    return root / MEDIA_SUBDIR / parts[0] / f"{parts[1]}.pdf"


def _scan_known(root: Path) -> set[str]:
    """Names (without extension) of the invoice PDFs already saved. Runs in the executor."""
    base = root / MEDIA_SUBDIR
    if not base.is_dir():
        return set()
    return {f.stem for f in base.glob("*/*.pdf")}


def _save_documents(root: Path, documents: dict[str, list[Document]]) -> None:
    """Write the new PDFs. Runs in the executor."""
    for contract_pk, docs in documents.items():
        folder = root / MEDIA_SUBDIR / safe_name(contract_pk)
        folder.mkdir(parents=True, exist_ok=True)
        for doc in docs:
            target = folder / f"{safe_name(doc.invoice_number)}.pdf"
            tmp = target.with_suffix(".tmp")
            tmp.write_bytes(doc.data)
            tmp.replace(target)


def _existing_files(root: Path, data: AcqueData) -> dict[tuple[str, str], str]:
    """Saved PDF (path relative to the media folder) of each invoice. Runs in the executor."""
    found: dict[tuple[str, str], str] = {}
    for contract_pk, contract in data.contracts.items():
        for invoice in contract.invoices:
            rel = f"{MEDIA_SUBDIR}/{safe_name(contract_pk)}/{safe_name(invoice.number)}.pdf"
            if (root / rel).is_file():
                found[(contract_pk, invoice.number)] = rel
    return found


class AcqueCoordinator(DataUpdateCoordinator[AcqueData]):
    """Ask the bridge for the portal data once per interval."""

    config_entry: AcqueConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: AcqueConfigEntry,
        client: BridgeClient,
    ) -> None:
        """Initialize."""
        hours = entry.options.get(CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=hours),
        )
        self.client = client
        self._login_failures = 0
        # (contract, invoice number) -> PDF path relative to the media folder.
        self.document_files: dict[tuple[str, str], str] = {}
        self._media_root = media_root(hass)

    def document_attributes(self, contract_pk: str, invoice_number: str) -> dict[str, str]:
        """Attributes that point to the saved PDF of an invoice (empty if none)."""
        rel = self.document_files.get((contract_pk, invoice_number))
        if rel is None:
            return {}
        attrs = {"pdf_file": str(self._media_root / rel)}
        # A signed link: opens in the browser without a token, but only for a while
        # (renewed at every update), and only for people who can see the entity.
        path = f"/api/{DOMAIN}/invoice/{safe_name(contract_pk)}/{safe_name(invoice_number)}"
        ttl = (self.update_interval or timedelta(hours=6)) * 2 + timedelta(hours=1)
        with contextlib.suppress(KeyError):  # no http component (tests)
            attrs["pdf_url"] = async_sign_path(self.hass, path, ttl)
        return attrs

    async def _async_update_data(self) -> AcqueData:
        try:
            known = await self.hass.async_add_executor_job(_scan_known, self._media_root)
            data = await self.client.async_refresh(known)
        except AcqueBridgeTokenError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AcqueAuthError as err:
            # Clear verdict: wrong credentials. Stop now so that the portal is
            # not hit again with them.
            raise ConfigEntryAuthFailed(str(err)) from err
        except (AcqueCaptchaError, AcqueLoginError) as err:
            self._login_failures += 1
            if self._login_failures >= MAX_LOGIN_FAILURES:
                raise ConfigEntryAuthFailed(
                    f"Login failed {self._login_failures} times in a row: {err}"
                ) from err
            raise UpdateFailed(f"The portal login did not complete: {err}") from err
        except AcqueConnectionError as err:
            raise UpdateFailed(f"Cannot reach the bridge: {err}") from err
        except AcqueError as err:
            raise UpdateFailed(f"Unexpected answer: {err}") from err
        self._login_failures = 0
        await self._async_store_documents(data)
        self._fire_new_invoice_events(self.data, data)
        return data

    async def _async_store_documents(self, data: AcqueData) -> None:
        """Save the new PDFs and remember where each invoice's PDF is. Never fails the update."""
        documents, data.documents = data.documents, {}
        try:
            if documents:
                await self.hass.async_add_executor_job(_save_documents, self._media_root, documents)
            self.document_files = await self.hass.async_add_executor_job(
                _existing_files, self._media_root, data
            )
        except OSError as err:
            _LOGGER.warning("Cannot save the invoice PDFs in %s: %s", self._media_root, err)

    def _fire_new_invoice_events(self, previous: AcqueData | None, data: AcqueData) -> None:
        """Fire an event for each invoice that was not there at the previous update."""
        if previous is None:
            return  # first update after startup: do not announce old invoices
        for contract_pk, contract in data.contracts.items():
            before = previous.contracts.get(contract_pk)
            if before is None:
                continue
            old = {invoice.number for invoice in before.invoices}
            for invoice in contract.invoices:
                if invoice.number in old:
                    continue
                self.hass.bus.async_fire(
                    EVENT_NEW_INVOICE,
                    {
                        "contract_pk": contract_pk,
                        "contract": contract.contract.title,
                        "invoice_number": invoice.number,
                        "amount": invoice.total,
                        "status": invoice.status,
                        "issue_date": invoice.issue_date.isoformat()
                        if invoice.issue_date
                        else None,
                        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
                        **self.document_attributes(contract_pk, invoice.number),
                    },
                )
