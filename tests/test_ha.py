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


# --- invoice PDFs ----------------------------------------------------------

PDF = b"%PDF-1.4 test"


def _with_pdf(number: str):
    import base64
    from copy import deepcopy

    payload = deepcopy(REFRESH)
    payload["accounts"][0]["documents"] = [
        {"invoice_number": number, "data": base64.b64encode(PDF).decode()}
    ]
    return parse_refresh(payload)


def test_parse_refresh_reads_documents_and_skips_garbage() -> None:
    import base64
    from copy import deepcopy

    payload = deepcopy(REFRESH)
    payload["accounts"][0]["documents"] = [
        {"invoice_number": "A1", "data": base64.b64encode(PDF).decode()},
        {"invoice_number": "A2", "data": base64.b64encode(b"<html>").decode()},  # not a PDF
        {"invoice_number": "A3", "data": "!!not base64!!"},
        {"data": "x"},
    ]
    docs = parse_refresh(payload).documents[PK]
    assert [(d.invoice_number, d.data) for d in docs] == [("A1", PDF)]
    assert parse_refresh(REFRESH).documents == {}  # older bridge: nothing


async def test_pdf_is_saved_exposed_and_never_kept_in_memory(hass: HomeAssistant, tmp_path) -> None:
    hass.config.media_dirs = {"local": str(tmp_path)}
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(f"{INIT}.async_refresh", return_value=_with_pdf("A2")) as refresh:
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert refresh.call_args.args == (set(),)  # nothing known yet: bridge may send PDFs
    assert (tmp_path / "myacque" / PK / "A2.pdf").read_bytes() == PDF
    assert entry.runtime_data.data.documents == {}  # the bytes are not retained

    state = hass.states.get("sensor.casa_last_invoice")
    assert state.attributes["pdf_url"].startswith(f"/api/myacque/invoice/{PK}/A2?authSig=")
    assert state.attributes["pdf_file"] == str(tmp_path / "myacque" / PK / "A2.pdf")

    # Next update: the saved PDF is reported to the bridge as already known.
    with patch(f"{INIT}.async_refresh", return_value=_data()) as refresh:
        await entry.runtime_data.async_refresh()
    assert refresh.call_args.args == ({"A2"},)


async def test_event_only_for_invoices_new_since_the_last_update(
    hass: HomeAssistant, tmp_path
) -> None:
    from copy import deepcopy

    from custom_components.myacque.const import EVENT_NEW_INVOICE

    hass.config.media_dirs = {"local": str(tmp_path)}
    events = []
    hass.bus.async_listen(EVENT_NEW_INVOICE, events.append)
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(f"{INIT}.async_refresh", return_value=_data()):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert events == []  # old invoices are not announced at startup

    payload = deepcopy(REFRESH)
    payload["accounts"][0]["invoices"].insert(
        0,
        {
            "total": 40.0,
            "status": "Da pagare",
            "docType": "Fattura",
            "issueDate": "15/12/2026",
            "expiryDate": "15/01/2027",
            "invoiceNumber": "NEW1",
            "residualToPay": 40.0,
            "isPayable": True,
        },
    )
    payload["accounts"][0]["documents"] = [
        {"invoice_number": "NEW1", "data": __import__("base64").b64encode(PDF).decode()}
    ]
    with patch(f"{INIT}.async_refresh", return_value=parse_refresh(payload)):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
    assert len(events) == 1
    data = events[0].data
    assert data["invoice_number"] == "NEW1" and data["amount"] == 40.0
    assert data["due_date"] == "2027-01-15"
    assert data["pdf_url"].startswith(f"/api/myacque/invoice/{PK}/NEW1?authSig=")
    assert data["pdf_file"].endswith(f"/myacque/{PK}/NEW1.pdf")

    with patch(f"{INIT}.async_refresh", return_value=parse_refresh(payload)):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
    assert len(events) == 1  # not announced twice


async def test_unwritable_media_folder_does_not_fail_the_update(
    hass: HomeAssistant, tmp_path
) -> None:
    blocked = tmp_path / "file"
    blocked.write_text("x")  # a file where a folder is needed
    hass.config.media_dirs = {"local": str(blocked)}
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(f"{INIT}.async_refresh", return_value=_with_pdf("A2")):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert "pdf_file" not in hass.states.get("sensor.casa_last_invoice").attributes


async def test_pdf_view_needs_login_or_a_signed_link(
    hass: HomeAssistant, aiohttp_client, hass_access_token, socket_enabled, tmp_path
) -> None:
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, "http", {})
    hass.config.media_dirs = {"local": str(tmp_path)}
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(f"{INIT}.async_refresh", return_value=_with_pdf("A2")):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    url = hass.states.get("sensor.casa_last_invoice").attributes["pdf_url"]
    path = f"/api/myacque/invoice/{PK}/A2"

    anonymous = await aiohttp_client(hass.http.app)
    assert (await anonymous.get(path)).status == 401  # never public
    resp = await anonymous.get(url)  # the signed link works without a token
    assert resp.status == 200 and resp.content_type == "application/pdf"
    assert await resp.read() == PDF

    logged_in = await aiohttp_client(
        hass.http.app, headers={"Authorization": f"Bearer {hass_access_token}"}
    )
    assert (await logged_in.get(path)).status == 200
    assert (await logged_in.get(f"/api/myacque/invoice/{PK}/MISSING")).status == 404
    assert (await logged_in.get(f"/api/myacque/invoice/{PK}/..")).status == 404


def test_invoice_path_cannot_leave_the_media_folder(tmp_path) -> None:
    from custom_components.myacque.coordinator import invoice_path

    assert invoice_path(tmp_path, "1", "A") == tmp_path / "myacque" / "1" / "A.pdf"
    for bad in (("..", "A"), ("1", ".."), (".", "A"), ("", "A"), ("1", "")):
        assert invoice_path(tmp_path, *bad) is None
    assert invoice_path(tmp_path, "../x", "A") == tmp_path / "myacque" / ".._x" / "A.pdf"


async def test_meter_reading_exposes_the_reading_history(hass: HomeAssistant, mock_fetch) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    attrs = hass.states.get("sensor.casa_meter_reading").attributes
    assert attrs["history"][0] == {"date": "2026-11-18", "value": 369.0, "type": "estimated"}
    assert attrs["history"][1]["type"] == "actual"
    # The "last actual reading" sensor keeps only its own reading.
    assert "history" not in hass.states.get("sensor.casa_last_actual_reading").attributes


async def test_websocket_summary_feeds_the_cards(
    hass: HomeAssistant, hass_ws_client, tmp_path
) -> None:
    hass.config.media_dirs = {"local": str(tmp_path)}
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(f"{INIT}.async_refresh", return_value=_with_pdf("A2")):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "myacque/summary"})
    result = (await client.receive_json())["result"]
    assert result["entry_id"] == entry.entry_id
    contract = result["contracts"][0]
    assert contract["contract_pk"] == PK
    assert contract["balance"]["balance"] == 12.5
    assert contract["last_invoice"]["number"] == "A2"
    assert contract["last_invoice"]["pdf_url"].startswith(f"/api/myacque/invoice/{PK}/A2?authSig=")
    dates = [r["date"] for r in contract["readings"]]
    assert dates == sorted(dates, reverse=True) and contract["readings"][0]["type"] in (
        "actual",
        "estimated",
    )

    await client.send_json({"id": 2, "type": "myacque/summary", "entry_id": "nope"})
    reply = await client.receive_json()
    assert reply["success"] is False and reply["error"]["code"] == "not_found"


async def test_cards_script_is_served_and_registered(
    hass: HomeAssistant, hass_client, socket_enabled
) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(f"{INIT}.async_refresh", return_value=_data()):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    client = await hass_client()
    resp = await client.get("/myacque_static/myacque-cards.js")
    assert resp.status == 200
    text = await resp.text()
    assert "myacque-billing-card" in text and "myacque-readings-card" in text
