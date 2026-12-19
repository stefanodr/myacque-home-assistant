"""A tiny fake of the MyAcque Browser Bridge, with synthetic data."""

from __future__ import annotations

from aiohttp import web

TOKEN = "bridge-token"
EMAIL = "mario.rossi@example.com"
PASSWORD = "correct-horse"
PK = "9900000000001"

ACCOUNT = {
    "alias": "CASA",
    "contract_pk": PK,
    "balance": 12.5,
    "expired_balance": 0.0,
    "not_expired_balance": 12.5,
    "meter_serial": "000000000123",
    "contract": {
        "stato": "Attivo",
        "contractId": "100000000001",
        "contractNumber": "3000000001",
        "alias": "CASA",
        "cat": "Domestico residenziale",
        "azienda": "Acque Spa",
        "contractPk": int(PK),
        "utility": "WATER",
        "fareDescription": "Domestico residente",
    },
    "readings": [
        {
            "total": "369.0",
            "readingDate": "2026-11-18",
            "readingType": "STIMA_AUTOMATICA",
            "unitMeasure": "mc",
        },
        {
            "total": "355.0",
            "readingDate": "2026-08-31",
            "readingType": "LETTURA_REALE",
            "unitMeasure": "mc",
        },
    ],
    "invoices": [
        {
            "total": 68.42,
            "status": "Pagata",
            "docType": "Fattura",
            "issueDate": "27/11/2026",
            "expiryDate": "28/12/2026",
            "invoiceNumber": "A1",
            "residualToPay": 0.0,
            "isPayable": False,
        },
        {
            "total": 12.5,
            "status": "Da pagare",
            "docType": "Fattura",
            "issueDate": "30/11/2026",
            "expiryDate": "30/12/2026",
            "invoiceNumber": "A2",
            "residualToPay": 12.5,
            "isPayable": True,
        },
    ],
}
REFRESH = {"contracts": [ACCOUNT["contract"]], "accounts": [ACCOUNT], **ACCOUNT}


class FakeBridge:
    """Fake server state."""

    def __init__(self) -> None:
        self.mode = "ok"  # ok | rejected | captcha | timeout | boom
        self.refreshes = 0
        self.old_format = False

    def _auth(self, request: web.Request) -> None:
        if request.headers.get("Authorization") != f"Bearer {TOKEN}":
            raise web.HTTPUnauthorized(
                text='{"detail": "API token non valido"}', content_type="application/json"
            )

    async def health(self, request: web.Request) -> web.Response:
        self._auth(request)
        return web.json_response({"ok": True})

    async def refresh(self, request: web.Request) -> web.Response:
        self._auth(request)
        body = await request.json()
        self.refreshes += 1
        if self.mode == "rejected" or body["password"] != PASSWORD:
            return web.json_response(
                {"detail": "login_rejected: Indirizzo email o password non validi"}, status=403
            )
        if self.mode == "captcha":
            return web.json_response({"detail": "login_rejected: Errore captcha"}, status=403)
        if self.mode == "timeout":
            return web.json_response(
                {"detail": "Gigya non ha completato l'autenticazione entro 100 secondi"}, status=502
            )
        if self.mode == "boom":
            return web.json_response({"detail": "API MyAcque /utenze: HTTP 500"}, status=502)
        if self.old_format:
            old = {
                k: v for k, v in ACCOUNT.items() if k not in ("contract", "readings", "invoices")
            }
            return web.json_response({"accounts": [old], **old})
        return web.json_response(REFRESH)

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/health", self.health)
        app.router.add_post("/refresh", self.refresh)
        return app
