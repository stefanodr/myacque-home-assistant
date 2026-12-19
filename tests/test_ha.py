"""Home Assistant level tests: config flow, setup, entities, failure handling."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.myacque.api import (
    AcqueAuthError,
    AcqueBridgeTokenError,
    AcqueCaptchaError,
    AcqueConnectionError,
    AcqueLoginError,
    parse_refresh,
)
from custom_components.myacque.const import (
    CONF_BRIDGE_TOKEN,
    CONF_BRIDGE_URL,
    CONF_SCAN_INTERVAL_HOURS,
    DOMAIN,
    MAX_LOGIN_FAILURES,
)

from .fake_bridge import PK, REFRESH

FORM = {
    CONF_EMAIL: "mario.rossi@example.com",
    CONF_PASSWORD: "pw",
    CONF_BRIDGE_URL: "http://local-myacque-browser:8099/",
    CONF_BRIDGE_TOKEN: "tok-secret-123",
}
# What is stored (trailing slash removed).
DATA = {**FORM, CONF_BRIDGE_URL: "http://local-myacque-browser:8099"}

CF = "custom_components.myacque.config_flow.BridgeClient"
INIT = "custom_components.myacque.BridgeClient"


def _data():
    return parse_refresh(REFRESH)


def _entry() -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, data=DATA, unique_id="mario.rossi@example.com")


@pytest.fixture
def mock_validate():
    with (
        patch(f"{CF}.async_health") as health,
        patch(f"{CF}.async_refresh", return_value=_data()) as refresh,
    ):
        yield health, refresh


@pytest.fixture
def mock_fetch():
    with patch(f"{INIT}.async_refresh", return_value=_data()) as m:
        yield m


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_user_flow_creates_entry(hass: HomeAssistant, mock_validate, mock_fetch) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA
    assert result["result"].unique_id == "mario.rossi@example.com"


@pytest.mark.parametrize(
    ("exc", "key"),
    [
        (AcqueAuthError("x"), "invalid_auth"),
        (AcqueBridgeTokenError("x"), "invalid_token"),
        (AcqueCaptchaError("x"), "captcha_required"),
        (AcqueLoginError("x"), "login_failed"),
        (AcqueConnectionError("x"), "cannot_connect"),
    ],
)
async def test_user_flow_errors(hass: HomeAssistant, exc, key) -> None:
    with patch(f"{CF}.async_health"), patch(f"{CF}.async_refresh", side_effect=exc):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}


async def test_bridge_down_is_reported_before_login(hass: HomeAssistant) -> None:
    with (
        patch(f"{CF}.async_health", side_effect=AcqueConnectionError("down")),
        patch(f"{CF}.async_refresh") as refresh,
    ):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert result["errors"] == {"base": "cannot_connect"}
    refresh.assert_not_called()  # no portal login if the bridge is unreachable


async def test_duplicate_account_aborts(hass: HomeAssistant, mock_validate) -> None:
    _entry().add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_entities_and_unload(hass: HomeAssistant, mock_fetch) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    by_suffix = {
        s.entity_id.split(".", 1)[1].removeprefix("casa_"): s for s in hass.states.async_all()
    }
    assert by_suffix["outstanding_balance"].state == "12.5"
    assert by_suffix["last_invoice"].state == "12.5"
    assert by_suffix["last_invoice"].attributes["invoice_number"] == "A2"
    assert by_suffix["last_invoice_due_date"].state == "2026-12-30"
    assert by_suffix["meter_reading"].state == "369.0"
    assert by_suffix["meter_reading"].attributes["reading_type"] == "estimated"
    assert by_suffix["last_actual_reading"].state == "355.0"
    assert by_suffix["unpaid_invoices"].state == "on"

    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("exc", [AcqueAuthError("bad"), AcqueBridgeTokenError("bad")])
async def test_clear_auth_failure_starts_reauth(hass: HomeAssistant, exc) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(f"{INIT}.async_refresh", side_effect=exc):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    assert any(
        f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress()
    )


async def test_unclear_login_failures_escalate_to_reauth(hass: HomeAssistant, mock_fetch) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data

    with patch(f"{INIT}.async_refresh", side_effect=AcqueLoginError("timeout")):
        for _ in range(MAX_LOGIN_FAILURES - 1):
            await coordinator.async_refresh()
            assert not coordinator.last_update_success
            assert not hass.config_entries.flow.async_progress()
        await coordinator.async_refresh()
    assert any(
        f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress()
    )


async def test_reauth_updates_credentials(hass: HomeAssistant, mock_validate, mock_fetch) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "new", CONF_BRIDGE_TOKEN: "newtok"}
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reauth_successful"
    assert entry.data[CONF_PASSWORD] == "new"
    assert entry.data[CONF_BRIDGE_TOKEN] == "newtok"


async def test_reconfigure_updates_bridge(hass: HomeAssistant, mock_fetch) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    with patch(f"{CF}.async_health"):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_BRIDGE_URL: "http://f82ae9ee-myacque-browser:8099/",
                CONF_BRIDGE_TOKEN: "newtok",
            },
        )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_BRIDGE_URL] == "http://f82ae9ee-myacque-browser:8099"
    assert entry.data[CONF_BRIDGE_TOKEN] == "newtok"
    assert entry.data[CONF_PASSWORD] == "pw"


@pytest.mark.parametrize(
    ("exc", "key"),
    [(AcqueBridgeTokenError("x"), "invalid_token"), (AcqueConnectionError("x"), "cannot_connect")],
)
async def test_reconfigure_errors_keep_old_settings(hass: HomeAssistant, exc, key) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    with patch(f"{CF}.async_health", side_effect=exc):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_BRIDGE_URL: "http://other:8099", CONF_BRIDGE_TOKEN: "bad"},
        )
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": key}
    assert entry.data[CONF_BRIDGE_URL] == "http://local-myacque-browser:8099"


async def test_options_flow(hass: HomeAssistant, mock_fetch) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL_HOURS: 3}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SCAN_INTERVAL_HOURS] == 3


async def test_diagnostics_redacts_personal_data(hass: HomeAssistant, mock_fetch) -> None:
    from custom_components.myacque.diagnostics import async_get_config_entry_diagnostics

    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    dump = str(await async_get_config_entry_diagnostics(hass, entry))
    for secret in (
        "mario.rossi",
        "3000000001",
        "000000000123",
        PK,
        "local-myacque-browser",
        "tok-secret-123",
    ):
        assert secret not in dump
    assert "'pw'" not in dump
