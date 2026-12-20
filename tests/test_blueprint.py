"""The notification blueprint, run for real by Home Assistant's automation engine."""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

SOURCE = Path(__file__).parent.parent / "blueprints/automation/myacque/invoice_alerts.yaml"
EVENT = "myacque_new_invoice"


async def _setup(hass: HomeAssistant, **inputs):
    target = Path(hass.config.path("blueprints/automation/myacque"))

    def _install() -> None:
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy(SOURCE, target / "invoice_alerts.yaml")

    await hass.async_add_executor_job(_install)
    calls = async_mock_service(hass, "notify", "phone")
    config = {
        "automation": {
            "use_blueprint": {
                "path": "myacque/invoice_alerts.yaml",
                "input": {"notify_service": "notify.phone", **inputs},
            }
        }
    }
    assert await async_setup_component(hass, "automation", config)
    await hass.async_block_till_done()
    return calls


async def test_new_invoice_notifies_and_opens_the_pdf(hass: HomeAssistant) -> None:
    calls = await _setup(hass)
    hass.bus.async_fire(
        EVENT,
        {
            "amount": 40.0,
            "due_date": "2027-01-15",
            "pdf_url": "/api/myacque/invoice/1/N1?authSig=x",
        },
    )
    await hass.async_block_till_done()
    assert len(calls) == 1
    data = calls[0].data
    assert data["title"] == "Nuova bolletta acqua"
    assert "40.00 €" in data["message"] and "15/01/2027" in data["message"]
    assert data["data"] == {
        "url": "/api/myacque/invoice/1/N1?authSig=x",
        "clickAction": "/api/myacque/invoice/1/N1?authSig=x",
    }


async def test_new_invoice_without_pdf_or_with_it_disabled(hass: HomeAssistant) -> None:
    calls = await _setup(hass, open_pdf=False)
    hass.bus.async_fire(EVENT, {"amount": 5, "due_date": None, "pdf_url": "/x"})
    await hass.async_block_till_done()
    assert len(calls) == 1 and calls[0].data["data"] == {}
    assert calls[0].data["message"].endswith("-")  # no due date: no crash


async def test_english(hass: HomeAssistant) -> None:
    calls = await _setup(hass, language="en")
    hass.bus.async_fire(EVENT, {"amount": 1, "due_date": "2027-01-15"})
    await hass.async_block_till_done()
    assert calls[0].data["title"] == "New water bill"
    assert calls[0].data["message"] == "1.00 €, due 15/01/2027"


async def test_new_invoice_alert_can_be_disabled(hass: HomeAssistant) -> None:
    calls = await _setup(hass, new_invoice_enabled=False)
    hass.bus.async_fire(EVENT, {"amount": 1})
    await hass.async_block_till_done()
    assert calls == []


@pytest.mark.parametrize(
    ("due", "unpaid", "expected"),
    [
        ("2026-12-21", "on", 1),  # due tomorrow and unpaid
        ("2026-12-21", "off", 0),  # already paid
        ("2026-12-22", "on", 0),  # not tomorrow
        ("2026-12-20", "on", 0),  # today, but the reminder is for 1 day before
    ],
)
async def test_due_date_reminder(hass: HomeAssistant, freezer, due, unpaid, expected) -> None:
    freezer.move_to(datetime(2026, 12, 20, 8, 59, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    hass.states.async_set("sensor.due", due)
    hass.states.async_set("binary_sensor.unpaid", unpaid)
    hass.states.async_set("sensor.amount", "68.42")
    calls = await _setup(
        hass,
        due_date_sensor="sensor.due",
        unpaid_sensor="binary_sensor.unpaid",
        amount_sensor="sensor.amount",
    )
    freezer.move_to(datetime(2026, 12, 20, 9, 0, 1, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == expected
    if expected:
        assert "domani" in calls[0].data["message"] and "68.42 €" in calls[0].data["message"]


async def test_due_date_reminder_can_be_set_to_the_due_day(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(datetime(2026, 12, 20, 8, 59, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    hass.states.async_set("sensor.due", "2026-12-20")
    calls = await _setup(hass, due_date_sensor="sensor.due", days_before=0)
    freezer.move_to(datetime(2026, 12, 20, 9, 0, 1, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 1 and "oggi" in calls[0].data["message"]


@pytest.mark.parametrize(
    ("last", "day", "expected"),
    [
        ("2026-10-01", 20, 1),  # old reading, right day
        ("2026-12-10", 20, 0),  # read 10 days ago
        ("2026-10-01", 19, 0),  # not the chosen day
    ],
)
async def test_self_reading_reminder(hass: HomeAssistant, freezer, last, day, expected) -> None:
    freezer.move_to(datetime(2026, 12, 20, 17, 59, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    hass.states.async_set("sensor.last_actual", "355", {"reading_date": last})
    calls = await _setup(
        hass, reading_enabled=True, last_actual_sensor="sensor.last_actual", reading_day=day
    )
    freezer.move_to(datetime(2026, 12, 20, 18, 0, 1, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == expected
    if expected:
        assert (
            "autolettura" in calls[0].data["message"] and "01/10/2026" in calls[0].data["message"]
        )
        assert calls[0].data["data"]["url"].endswith("/dati-utenza/autolettura")


async def test_self_reading_reminder_is_off_by_default(hass: HomeAssistant, freezer) -> None:
    freezer.move_to(datetime(2026, 12, 20, 17, 59, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    hass.states.async_set("sensor.last_actual", "355", {"reading_date": "2026-10-01"})
    calls = await _setup(hass, last_actual_sensor="sensor.last_actual")
    freezer.move_to(datetime(2026, 12, 20, 18, 0, 1, tzinfo=dt_util.DEFAULT_TIME_ZONE))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert calls == []


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (datetime(2026, 12, 31), 1),  # last day of a 31-day month
        (datetime(2026, 11, 30), 1),  # last day of a 30-day month
        (datetime(2027, 2, 28), 1),  # last day of February
        (datetime(2026, 12, 30), 0),
        (datetime(2026, 12, 1), 0),
    ],
)
async def test_self_reading_reminder_on_the_last_day_of_the_month(
    hass: HomeAssistant, freezer, today, expected
) -> None:
    tz = dt_util.DEFAULT_TIME_ZONE
    freezer.move_to(today.replace(hour=17, minute=59, tzinfo=tz))
    hass.states.async_set("sensor.last_actual", "355", {"reading_date": "2026-06-01"})
    calls = await _setup(
        hass, reading_enabled=True, last_actual_sensor="sensor.last_actual", reading_day=0
    )
    freezer.move_to(today.replace(hour=18, minute=0, second=1, tzinfo=tz))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == expected
