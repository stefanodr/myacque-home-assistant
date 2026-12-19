"""Base entity for the Acque SpA integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ContractData
from .const import BASE_URL, DOMAIN
from .coordinator import AcqueCoordinator


class AcqueEntity(CoordinatorEntity[AcqueCoordinator]):
    """Entity bound to one supply contract."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AcqueCoordinator, contract_pk: str, key: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._contract_pk = contract_pk
        # Stable: never change unique ids once released.
        self._attr_unique_id = f"{contract_pk}_{key}"
        contract = coordinator.data.contracts[contract_pk].contract
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, contract_pk)},
            name=contract.title,
            manufacturer="Acque SpA",
            model=contract.category or "Water supply",
            serial_number=coordinator.data.contracts[contract_pk].meter_serial,
            configuration_url=BASE_URL,
        )

    @property
    def contract_data(self) -> ContractData | None:
        """Current data of the contract (None if it disappeared)."""
        return self.coordinator.data.contracts.get(self._contract_pk)

    @property
    def available(self) -> bool:
        """Available while the contract is still reported by the portal."""
        return super().available and self.contract_data is not None
