"""Config flow for the MyAcque integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    AcqueAuthError,
    AcqueBridgeTokenError,
    AcqueCaptchaError,
    AcqueConnectionError,
    AcqueError,
    AcqueLoginError,
    BridgeClient,
)
from .const import (
    CONF_BRIDGE_TOKEN,
    CONF_BRIDGE_URL,
    CONF_SCAN_INTERVAL_HOURS,
    DEFAULT_BRIDGE_URL,
    DEFAULT_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_SCAN_INTERVAL_HOURS,
    MIN_SCAN_INTERVAL_HOURS,
)
from .coordinator import AcqueConfigEntry

_LOGGER = logging.getLogger(__name__)


def _password() -> TextSelector:
    return TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class AcqueConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow."""

    VERSION = 1

    async def _async_validate(
        self, bridge_url: str, token: str, email: str, password: str
    ) -> str | None:
        """Check the bridge and do a real login. Returns an error key or None."""
        client = BridgeClient(
            async_get_clientsession(self.hass), bridge_url, token, email, password
        )
        try:
            await client.async_health()
            # A full refresh: signs in with a real browser, so it can take a while.
            await client.async_refresh()
        except AcqueBridgeTokenError:
            return "invalid_token"
        except AcqueAuthError:
            return "invalid_auth"
        except AcqueCaptchaError as err:
            _LOGGER.warning("The portal login asked for a CAPTCHA: %s", err)
            return "captcha_required"
        except AcqueLoginError as err:
            _LOGGER.warning("The portal login did not complete: %s", err)
            return "login_failed"
        except AcqueConnectionError as err:
            _LOGGER.warning("Cannot reach the MyAcque Browser Bridge: %s", err)
            return "cannot_connect"
        except AcqueError as err:
            _LOGGER.error("Unexpected answer during setup: %s", err)
            return "unknown"
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the portal credentials and the bridge settings."""
        errors: dict[str, str] = {}
        defaults = user_input or {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            bridge_url = user_input[CONF_BRIDGE_URL].strip().rstrip("/")
            self._async_abort_entries_match({CONF_EMAIL: email})
            error = await self._async_validate(
                bridge_url, user_input[CONF_BRIDGE_TOKEN], email, user_input[CONF_PASSWORD]
            )
            if error is None:
                await self.async_set_unique_id(email.lower())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=email,
                    data={
                        CONF_EMAIL: email,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_BRIDGE_URL: bridge_url,
                        CONF_BRIDGE_TOKEN: user_input[CONF_BRIDGE_TOKEN],
                    },
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL, default=defaults.get(CONF_EMAIL, "")): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="username")
                    ),
                    vol.Required(CONF_PASSWORD): _password(),
                    vol.Required(
                        CONF_BRIDGE_URL, default=defaults.get(CONF_BRIDGE_URL, DEFAULT_BRIDGE_URL)
                    ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
                    vol.Required(CONF_BRIDGE_TOKEN): _password(),
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start re-authentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask again for the password and the bridge token."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_validate(
                entry.data[CONF_BRIDGE_URL],
                user_input[CONF_BRIDGE_TOKEN],
                entry.data[CONF_EMAIL],
                user_input[CONF_PASSWORD],
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_BRIDGE_TOKEN: user_input[CONF_BRIDGE_TOKEN],
                    },
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): _password(),
                    vol.Required(
                        CONF_BRIDGE_TOKEN, default=entry.data[CONF_BRIDGE_TOKEN]
                    ): _password(),
                }
            ),
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the bridge address and token without removing the integration."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            bridge_url = user_input[CONF_BRIDGE_URL].strip().rstrip("/")
            token = user_input[CONF_BRIDGE_TOKEN]
            # Only the bridge is checked (reachable, token accepted): no portal login.
            client = BridgeClient(
                async_get_clientsession(self.hass),
                bridge_url,
                token,
                entry.data[CONF_EMAIL],
                entry.data[CONF_PASSWORD],
            )
            try:
                await client.async_health()
            except AcqueBridgeTokenError:
                errors["base"] = "invalid_token"
            except AcqueConnectionError as err:
                _LOGGER.warning("Cannot reach the MyAcque Browser Bridge: %s", err)
                errors["base"] = "cannot_connect"
            except AcqueError as err:
                _LOGGER.error("Unexpected answer from the bridge: %s", err)
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_BRIDGE_URL: bridge_url, CONF_BRIDGE_TOKEN: token},
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_BRIDGE_URL,
                        default=(user_input or entry.data).get(CONF_BRIDGE_URL),
                    ): TextSelector(TextSelectorConfig(type=TextSelectorType.URL)),
                    vol.Required(
                        CONF_BRIDGE_TOKEN,
                        default=(user_input or entry.data).get(CONF_BRIDGE_TOKEN),
                    ): _password(),
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: AcqueConfigEntry) -> AcqueOptionsFlow:
        """Return the options flow."""
        return AcqueOptionsFlow()


class AcqueOptionsFlow(OptionsFlowWithReload):
    """Options: how often the portal is polled."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(
                data={CONF_SCAN_INTERVAL_HOURS: int(user_input[CONF_SCAN_INTERVAL_HOURS])}
            )

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL_HOURS, default=current): NumberSelector(
                        NumberSelectorConfig(
                            min=MIN_SCAN_INTERVAL_HOURS,
                            max=MAX_SCAN_INTERVAL_HOURS,
                            step=1,
                            unit_of_measurement="h",
                            mode=NumberSelectorMode.BOX,
                        )
                    )
                }
            ),
        )
