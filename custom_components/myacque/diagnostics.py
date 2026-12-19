"""Diagnostics for the Acque SpA integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .const import CONF_BRIDGE_TOKEN, CONF_BRIDGE_URL
from .coordinator import AcqueConfigEntry

TO_REDACT = {
    CONF_EMAIL,
    CONF_PASSWORD,
    CONF_BRIDGE_TOKEN,
    CONF_BRIDGE_URL,
    "contract_pk",
    "contract_id",
    "contract_number",
    "alias",
    "number",
    "meter_serial",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AcqueConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics."""
    data = entry.runtime_data.data
    return async_redact_data(
        {
            "entry": dict(entry.data),
            "options": dict(entry.options),
            "contracts": [
                {
                    "contract": asdict(item.contract),
                    "meter_serial": item.meter_serial,
                    "balance": asdict(item.balance) if item.balance else None,
                    "invoices": len(item.invoices),
                    "last_invoice": asdict(item.last_invoice) if item.last_invoice else None,
                    "readings": [asdict(r) for r in item.readings],
                }
                for item in data.contracts.values()
            ],
        },
        TO_REDACT,
    )
