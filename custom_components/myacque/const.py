"""Constants for the Acque SpA integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "myacque"

CONF_SCAN_INTERVAL_HOURS: Final = "scan_interval_hours"
DEFAULT_SCAN_INTERVAL_HOURS: Final = 6
MIN_SCAN_INTERVAL_HOURS: Final = 1
MAX_SCAN_INTERVAL_HOURS: Final = 24
DEFAULT_SCAN_INTERVAL: Final = timedelta(hours=DEFAULT_SCAN_INTERVAL_HOURS)

# Customer portal (only used as the device link)
BASE_URL: Final = "https://my.acque.net"

# MyAcque Browser Bridge (Home Assistant app) -------------------------------
CONF_BRIDGE_URL: Final = "bridge_url"
CONF_BRIDGE_TOKEN: Final = "bridge_token"
# Internal hostname of the app on the Home Assistant network.
DEFAULT_BRIDGE_URL: Final = "http://f82ae9ee-myacque-browser:8099"
USER_AGENT: Final = (
    "HomeAssistant-MyAcque/0.1 (+https://github.com/stefanodr/myacque-home-assistant)"
)
HEALTH_TIMEOUT: Final = 15
# The bridge opens a real browser and may wait up to ~100 s for the login.
REFRESH_TIMEOUT: Final = 240
# Consecutive failed logins (no clear verdict) before asking for re-authentication,
# so that a wrong password does not keep hitting the portal.
MAX_LOGIN_FAILURES: Final = 3

# Invoice PDFs are saved under <media folder>/myacque/<contract>/<invoice>.pdf
MEDIA_SUBDIR: Final = "myacque"
EVENT_NEW_INVOICE: Final = "myacque_new_invoice"

CURRENCY_EUR: Final = "EUR"
