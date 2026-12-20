"""Sensors for the Acque SpA integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import ContractData
from .const import CURRENCY_EUR
from .coordinator import AcqueConfigEntry, AcqueCoordinator
from .entity import AcqueEntity

PARALLEL_UPDATES = 0

_READING_KINDS = {"LETTURA_REALE": "actual", "STIMA_AUTOMATICA": "estimated"}


@dataclass(frozen=True, kw_only=True)
class AcqueSensorDescription(SensorEntityDescription):
    """Describe an Acque sensor."""

    value_fn: Callable[[ContractData], float | str | date | None]
    attrs_fn: Callable[[ContractData], dict[str, Any]] | None = None


def _reading_attrs(data: ContractData, actual: bool) -> dict[str, Any]:
    reading = data.last_actual_reading if actual else data.last_reading
    if reading is None:
        return {}
    attrs: dict[str, Any] = {
        "reading_date": reading.day.isoformat(),
        "reading_type": _READING_KINDS.get(reading.kind, reading.kind.lower()),
        "meter_serial": data.meter_serial,
    }
    if not actual:
        # The portal's reading history (actual and estimated), newest first. These are
        # self-readings and occasional readings by the supplier, not monthly consumption.
        attrs["history"] = [
            {
                "date": item.day.isoformat(),
                "value": item.value,
                "type": _READING_KINDS.get(item.kind, item.kind.lower()),
            }
            for item in data.readings
        ]
    return attrs


def _invoice_attrs(data: ContractData) -> dict[str, Any]:
    invoice = data.last_invoice
    if invoice is None:
        return {}
    return {
        "invoice_number": invoice.number,
        "document_type": invoice.doc_type,
        "status": invoice.status,
        "issue_date": invoice.issue_date.isoformat() if invoice.issue_date else None,
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "residual_to_pay": invoice.residual,
    }


SENSORS: tuple[AcqueSensorDescription, ...] = (
    AcqueSensorDescription(
        key="balance",
        translation_key="balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EUR,
        suggested_display_precision=2,
        value_fn=lambda d: d.balance.balance if d.balance else None,
    ),
    AcqueSensorDescription(
        key="overdue_balance",
        translation_key="overdue_balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EUR,
        suggested_display_precision=2,
        value_fn=lambda d: d.balance.expired if d.balance else None,
    ),
    AcqueSensorDescription(
        key="last_invoice",
        translation_key="last_invoice",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=CURRENCY_EUR,
        suggested_display_precision=2,
        value_fn=lambda d: d.last_invoice.total if d.last_invoice else None,
        attrs_fn=_invoice_attrs,
    ),
    AcqueSensorDescription(
        key="last_invoice_due_date",
        translation_key="last_invoice_due_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d: d.last_invoice.due_date if d.last_invoice else None,
    ),
    AcqueSensorDescription(
        key="last_invoice_status",
        translation_key="last_invoice_status",
        value_fn=lambda d: d.last_invoice.status if d.last_invoice else None,
    ),
    AcqueSensorDescription(
        key="meter_reading",
        translation_key="meter_reading",
        device_class=SensorDeviceClass.WATER,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        suggested_display_precision=0,
        value_fn=lambda d: d.last_reading.value if d.last_reading else None,
        attrs_fn=lambda d: _reading_attrs(d, actual=False),
    ),
    AcqueSensorDescription(
        key="last_actual_reading",
        translation_key="last_actual_reading",
        device_class=SensorDeviceClass.WATER,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        suggested_display_precision=0,
        value_fn=lambda d: d.last_actual_reading.value if d.last_actual_reading else None,
        attrs_fn=lambda d: _reading_attrs(d, actual=True),
    ),
    AcqueSensorDescription(
        key="last_reading_date",
        translation_key="last_reading_date",
        device_class=SensorDeviceClass.DATE,
        value_fn=lambda d: d.last_reading.day if d.last_reading else None,
    ),
    AcqueSensorDescription(
        key="contract_status",
        translation_key="contract_status",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.contract.status or None,
        attrs_fn=lambda d: {
            "contract_number": d.contract.contract_number,
            "category": d.contract.category,
            "tariff": d.contract.fare,
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AcqueConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        AcqueSensor(coordinator, pk, description)
        for pk in coordinator.data.contracts
        for description in SENSORS
    )


class AcqueSensor(AcqueEntity, SensorEntity):
    """A value read from the portal."""

    entity_description: AcqueSensorDescription

    def __init__(
        self,
        coordinator: AcqueCoordinator,
        contract_pk: str,
        description: AcqueSensorDescription,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, contract_pk, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | str | date | None:
        """Return the value."""
        data = self.contract_data
        return self.entity_description.value_fn(data) if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return extra attributes."""
        data = self.contract_data
        fn = self.entity_description.attrs_fn
        attrs = fn(data) if data and fn else None
        if data and data.last_invoice and self.entity_description.key == "last_invoice":
            pdf = self.coordinator.document_attributes(self._contract_pk, data.last_invoice.number)
            if pdf:
                attrs = {**(attrs or {}), **pdf}
        return attrs
