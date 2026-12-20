"""WebSocket API used by the MyAcque dashboard cards."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .api import ContractData, Invoice
from .const import DOMAIN
from .coordinator import AcqueConfigEntry, AcqueCoordinator

_READING_KINDS = {"LETTURA_REALE": "actual", "STIMA_AUTOMATICA": "estimated"}


def _iso(value: Any) -> str | None:
    return value.isoformat() if value else None


def _invoice(coordinator: AcqueCoordinator, contract_pk: str, item: Invoice) -> dict[str, Any]:
    return {
        "number": item.number,
        "total": item.total,
        "residual": item.residual,
        "status": item.status,
        "type": item.doc_type,
        "issue_date": _iso(item.issue_date),
        "due_date": _iso(item.due_date),
        "pdf_url": coordinator.document_attributes(contract_pk, item.number).get("pdf_url"),
    }


def _contract(
    coordinator: AcqueCoordinator, contract_pk: str, data: ContractData
) -> dict[str, Any]:
    invoices = sorted(
        data.invoices, key=lambda i: i.issue_date.isoformat() if i.issue_date else "", reverse=True
    )
    last = data.last_invoice
    return {
        "contract_pk": contract_pk,
        "title": data.contract.title,
        "utility": data.contract.utility,
        "status": data.contract.status,
        "meter_serial": data.meter_serial,
        "balance": (
            {
                "balance": data.balance.balance,
                "overdue": data.balance.expired,
                "not_overdue": data.balance.non_expired,
            }
            if data.balance
            else None
        ),
        "last_invoice": _invoice(coordinator, contract_pk, last) if last else None,
        "unpaid_invoices": [
            _invoice(coordinator, contract_pk, i) for i in invoices if i.residual > 0
        ],
        "readings": [
            {
                "date": item.day.isoformat(),
                "value": item.value,
                "type": _READING_KINDS.get(item.kind, item.kind.lower()),
                "unit": item.unit,
            }
            for item in sorted(data.readings, key=lambda r: r.day, reverse=True)
        ],
    }


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register the WebSocket commands."""
    websocket_api.async_register_command(hass, ws_summary)


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/summary", vol.Optional("entry_id"): str}
)
@callback
def ws_summary(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return what the cards show: balance, invoices and readings of each contract."""
    entries: list[AcqueConfigEntry] = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
        and entry.runtime_data.data is not None
        and (msg.get("entry_id") in (None, entry.entry_id))
    ]
    if not entries:
        connection.send_error(msg["id"], "not_found", "No MyAcque data available")
        return
    entry = entries[0]
    coordinator = entry.runtime_data
    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "contracts": [
                _contract(coordinator, pk, data) for pk, data in coordinator.data.contracts.items()
            ],
        },
    )
