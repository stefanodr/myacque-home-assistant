"""Data update coordinator for the MyAcque integration."""

from __future__ import annotations

import logging
from datetime import timedelta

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
)
from .const import (
    CONF_SCAN_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_LOGIN_FAILURES,
)

_LOGGER = logging.getLogger(__name__)

type AcqueConfigEntry = ConfigEntry[AcqueCoordinator]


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

    async def _async_update_data(self) -> AcqueData:
        try:
            data = await self.client.async_refresh()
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
        return data
