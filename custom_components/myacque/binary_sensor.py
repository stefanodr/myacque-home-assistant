"""Binary sensors for the Acque SpA integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AcqueConfigEntry, AcqueCoordinator
from .entity import AcqueEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqueConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(AcqueUnpaidInvoices(coordinator, pk) for pk in coordinator.data.contracts)


class AcqueUnpaidInvoices(AcqueEntity, BinarySensorEntity):
    """On when there is something left to pay."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "unpaid_invoices"

    def __init__(self, coordinator: AcqueCoordinator, contract_pk: str) -> None:
        """Initialize."""
        super().__init__(coordinator, contract_pk, "unpaid_invoices")

    @property
    def is_on(self) -> bool | None:
        """Return True if a balance or an unpaid invoice exists."""
        data = self.contract_data
        if data is None or (data.balance is None and not data.invoices):
            return None
        owed = data.balance.balance > 0 if data.balance else False
        return owed or bool(data.unpaid_invoices)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the unpaid invoices."""
        data = self.contract_data
        if data is None:
            return None
        return {
            "unpaid_count": len(data.unpaid_invoices),
            "unpaid_invoices": [
                {
                    "number": i.number,
                    "residual_to_pay": i.residual,
                    "due_date": i.due_date.isoformat() if i.due_date else None,
                }
                for i in data.unpaid_invoices
            ],
        }
