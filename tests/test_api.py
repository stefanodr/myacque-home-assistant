"""Tests for the bridge client against a fake bridge."""

from __future__ import annotations

from datetime import date

import aiohttp
import pytest
from aiohttp.test_utils import TestServer

from custom_components.myacque.api import (
    AcqueApiError,
    AcqueAuthError,
    AcqueBridgeTokenError,
    AcqueCaptchaError,
    AcqueConnectionError,
    AcqueLoginError,
    BridgeClient,
    parse_readings,
)

from .fake_bridge import EMAIL, PASSWORD, PK, TOKEN, FakeBridge


@pytest.fixture
async def bridge(socket_enabled):
    fake = FakeBridge()
    server = TestServer(fake.app())
    await server.start_server()
    async with aiohttp.ClientSession() as session:
        yield fake, session, str(server.make_url("")).rstrip("/")
    await server.close()


def _client(session, base, password=PASSWORD, token=TOKEN) -> BridgeClient:
    return BridgeClient(session, base, token, EMAIL, password)


async def test_refresh_parses_everything(bridge) -> None:
    _, session, base = bridge
    data = await _client(session, base).async_refresh()
    item = data.contracts[PK]
    assert item.contract.title == "CASA"
    assert item.balance and item.balance.balance == 12.5
    assert item.last_invoice and item.last_invoice.number == "A2"
    assert [i.number for i in item.unpaid_invoices] == ["A2"]
    assert item.last_reading and item.last_reading.value == 369.0
    assert item.last_actual_reading and item.last_actual_reading.day == date(2026, 8, 31)
    assert item.meter_serial == "000000000123"


async def test_health_ok_and_wrong_token(bridge) -> None:
    _, session, base = bridge
    await _client(session, base).async_health()
    with pytest.raises(AcqueBridgeTokenError):
        await _client(session, base, token="nope").async_health()


@pytest.mark.parametrize(
    ("mode", "exc"),
    [
        ("rejected", AcqueAuthError),
        ("captcha", AcqueCaptchaError),
        ("timeout", AcqueLoginError),
        ("boom", AcqueApiError),
    ],
)
async def test_error_mapping(bridge, mode, exc) -> None:
    fake, session, base = bridge
    fake.mode = mode
    with pytest.raises(exc):
        await _client(session, base).async_refresh()


async def test_wrong_password(bridge) -> None:
    _, session, base = bridge
    with pytest.raises(AcqueAuthError):
        await _client(session, base, password="nope").async_refresh()


async def test_old_bridge_is_reported(bridge) -> None:
    fake, session, base = bridge
    fake.old_format = True
    with pytest.raises(AcqueApiError, match="too old"):
        await _client(session, base).async_refresh()


async def test_bridge_down(socket_enabled) -> None:
    async with aiohttp.ClientSession() as session:
        with pytest.raises(AcqueConnectionError):
            await BridgeClient(session, "http://127.0.0.1:9", TOKEN, EMAIL, PASSWORD).async_health()


def test_parse_readings_skips_bad_rows() -> None:
    rows = [
        {"total": "x", "readingDate": "2026-01-01"},
        {"total": "5", "readingDate": "bad"},
        {"total": "7.5", "readingDate": "2026-02-01", "readingType": "LETTURA_REALE"},
    ]
    assert [r.value for r in parse_readings(rows)] == [7.5]
