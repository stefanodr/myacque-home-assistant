"""Tests for the MyAcque Browser Bridge server (Chromium replaced by fakes)."""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import httpx
import pytest

SERVER = Path(__file__).parent.parent / "myacque_browser" / "rootfs" / "server.py"
TOKEN = "t0ken"
HDR = {"Authorization": f"Bearer {TOKEN}"}
BODY = {"email": "a@example.com", "password": "pw"}


@pytest.fixture
def server(monkeypatch):
    spec = importlib.util.spec_from_file_location("bridge_server", SERVER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.TOKEN = TOKEN
    module.LOCK = asyncio.Lock()
    return module


@pytest.fixture
def client(server):
    transport = httpx.ASGITransport(app=server.app)
    return httpx.AsyncClient(transport=transport, base_url="http://bridge")


class FakeBrowser:
    def __init__(self):
        self.closed = 0

    async def close(self):
        self.closed += 1


def patch_flow(server, monkeypatch, *, login=None, fetch=None, delay=0.0):
    state = {"logout": 0, "browser": FakeBrowser(), "active": 0, "max_active": 0}

    async def page_login(email, password):
        assert (email, password) == (BODY["email"], BODY["password"])
        if login:
            raise login
        return state["browser"], object(), object()

    async def fetch_data(context, page, known=None):
        state["active"] += 1
        state["max_active"] = max(state["max_active"], state["active"])
        await asyncio.sleep(delay)
        state["active"] -= 1
        if fetch:
            raise fetch
        return {"accounts": []}

    async def portal_logout(context, page):
        state["logout"] += 1

    monkeypatch.setattr(server, "page_login", page_login)
    monkeypatch.setattr(server, "fetch_data", fetch_data)
    monkeypatch.setattr(server, "portal_logout", portal_logout)
    return state


async def test_token_is_required(client) -> None:
    assert (await client.get("/health")).status_code == 401
    assert (
        await client.get("/health", headers={"Authorization": "Bearer nope"})
    ).status_code == 401
    ok = await client.get("/health", headers=HDR)
    assert ok.status_code == 200 and ok.json()["ok"] is True


async def test_empty_token_never_authenticates(client, server) -> None:
    server.TOKEN = ""
    assert (await client.get("/health", headers={"Authorization": "Bearer "})).status_code == 401


async def test_refresh_logs_out_and_closes_browser(client, server, monkeypatch) -> None:
    state = patch_flow(server, monkeypatch)
    resp = await client.post("/refresh", json=BODY, headers=HDR)
    assert resp.status_code == 200
    assert state["logout"] == 1 and state["browser"].closed == 1


async def test_rejected_login_is_403_without_logout(client, server, monkeypatch) -> None:
    state = patch_flow(server, monkeypatch, login=server.LoginRejected("Password non valida"))
    resp = await client.post("/refresh", json=BODY, headers=HDR)
    assert resp.status_code == 403
    assert resp.json()["detail"] == "login_rejected: Password non valida"
    assert state["logout"] == 0  # never signed in, nothing to sign out


async def test_failure_after_login_still_logs_out(client, server, monkeypatch) -> None:
    state = patch_flow(server, monkeypatch, fetch=RuntimeError("API MyAcque /utenze: HTTP 500"))
    resp = await client.post("/refresh", json=BODY, headers=HDR)
    assert resp.status_code == 502 and "HTTP 500" in resp.json()["detail"]
    assert state["logout"] == 1 and state["browser"].closed == 1


async def test_refreshes_are_serialized(client, server, monkeypatch) -> None:
    state = patch_flow(server, monkeypatch, delay=0.05)
    results = await asyncio.gather(
        *(client.post("/refresh", json=BODY, headers=HDR) for _ in range(3))
    )
    assert all(r.status_code == 200 for r in results)
    assert state["max_active"] == 1


# --- find_tid ---------------------------------------------------------------

HTML = (
    '<div data-url="/bin/acea-myacea/utenze?tid=' + "a" * 32 + '&amp;op=hp"></div>'
    '<div data-url="/bin/acea-myacea/invoicesAndBalance?tid='
    + "b"
    * 32
    + '&amp;saldo=on&amp;contractPk="></div>'
    '<div data-url="/bin/acea-myacea/invoicesAndBalance?tid='
    + "c"
    * 32
    + '&amp;saldo=on&amp;contractPk="></div>'
    '<div data-url="/bin/acea-myacea/invoicesAndBalance?tid='
    + "d" * 32
    + '&amp;path=/x/invoices_table"></div>'
)


def test_find_tid(server) -> None:
    assert server.find_tid(HTML, "/bin/acea-myacea/utenze") == ["a" * 32]
    assert server.find_tid(HTML, "/bin/acea-myacea/invoicesAndBalance", "saldo=on") == [
        "b" * 32,
        "c" * 32,
    ]
    assert server.find_tid(HTML, "/bin/acea-myacea/invoicesAndBalance", "invoices_table") == [
        "d" * 32
    ]
    assert server.find_tid("<p>nothing</p>", "/bin/acea-myacea/utenze") == []


# --- fetch_data with a fake browser context -------------------------------


class FakeResponse:
    def __init__(self, data, ok=True, status=200, body=b""):
        self._data, self.ok, self.status, self._body = data, ok, status, body

    async def json(self):
        return self._data

    async def body(self):
        return self._body


class FakeRequest:
    def __init__(self, pdf=b"%PDF-1.4 fake"):
        self.calls = []
        self.pdf = pdf

    async def get(self, url, params=None, headers=None):
        params = params or {}
        self.calls.append((url, dict(params)))
        if url.endswith("/utenze"):
            return FakeResponse(
                {
                    "data": [
                        {
                            "contractPk": 99,
                            "alias": "CASA",
                            "stato": "Attivo",
                            "intestat": "MARIO ROSSI",
                            "indirizzo": "VIA ROMA 1",
                            "taxCode": "XXXX",
                        }
                    ]
                }
            )
        if url.endswith("/invoicesAndBalance") and "saldo" in params:
            if params["tid"] == "b" * 32:
                return FakeResponse({"result": "KO"})
            return FakeResponse(
                {
                    "result": "OK",
                    "body": {"balance": 5.0, "expiredBalance": 0.0, "nonExpiredBalance": 5.0},
                }
            )
        if url.endswith("/invoicesAndBalance"):
            return FakeResponse(
                {
                    "result": "OK",
                    "body": {
                        "invoices": [
                            {
                                "total": 10.0,
                                "status": "Da pagare",
                                "docType": "Fattura",
                                "issueDate": "01/12/2026",
                                "expiryDate": "31/12/2026",
                                "invoiceNumber": "A2",
                                "residualToPay": 10.0,
                                "isPayable": True,
                                "taxCode": "XXXX",
                                "documentLink": "%2Fdownload%3Fcode%3Dsecret",
                            }
                        ]
                    },
                }
            )
        if url.endswith("/readingsHistory"):
            return FakeResponse(
                {
                    "result": "OK",
                    "body": {
                        "meterSerialNumber": "123",
                        "readings": [
                            {
                                "total": "369.0",
                                "readingDate": "2026-11-18",
                                "readingType": "STIMA_AUTOMATICA",
                                "unitMeasure": "mc",
                                "extra": "x",
                            }
                        ],
                    },
                }
            )
        if "/download?code=" in url:
            return FakeResponse(None, body=self.pdf)
        raise AssertionError(url)


class FakeContext:
    def __init__(self, pdf=b"%PDF-1.4 fake"):
        self.request = FakeRequest(pdf)


class FakePage:
    def __init__(self):
        self.visited = []
        self._html = ""

    async def goto(self, url, **kwargs):
        self.visited.append(url)
        self._html = (
            HTML
            if "privato" in url
            else (
                '<div data-url="/bin/acea-myacea/invoicesAndBalance?tid='
                + "d" * 32
                + '&amp;path=/x/invoices_table"></div>'
                if "fatture" in url
                else ""
            )
        )

    async def content(self):
        return self._html


async def test_fetch_data_uses_page_tids_and_strips_personal_data(server) -> None:
    context, page = FakeContext(), FakePage()
    data = await server.fetch_data(context, page)

    # Navigates like a user: home, readings page, invoices page.
    assert any("privato" in u for u in page.visited)
    assert any("storico-letture?contractPk=99" in u for u in page.visited)
    assert any("fatture?contractPk=99" in u for u in page.visited)

    calls = {
        url.rsplit("/", 1)[1] + str(sorted(p.get("saldo", ""))): p
        for url, p in context.request.calls
    }
    tids = [p["tid"] for url, p in context.request.calls if "tid" in p]
    assert "a" * 32 in tids and "d" * 32 in tids and "c" * 32 in tids  # from the pages
    assert calls  # sanity

    account = data["accounts"][0]
    assert account["balance"] == 5.0  # second saldo template answered
    assert account["readings"] == [
        {
            "total": "369.0",
            "readingDate": "2026-11-18",
            "readingType": "STIMA_AUTOMATICA",
            "unitMeasure": "mc",
        }
    ]
    dump = str(data)
    for secret in ("MARIO ROSSI", "VIA ROMA", "XXXX", "secret", "documentLink"):
        assert secret not in dump
    assert account["invoices"][0]["invoiceNumber"] == "A2"
    # Backwards compatible top-level fields of the first contract.
    assert data["balance"] == 5.0 and data["unpaid_invoices"] == 1


async def test_credentials_never_appear_in_errors_or_logs(
    client, server, monkeypatch, capsys
) -> None:
    body = {"email": "mario.rossi@example.com", "password": "S3cr3t-pw-9"}

    async def page_login(email, password):
        # Playwright echoes the filled value in its error text.
        raise RuntimeError(f'Locator.fill: Timeout\n - fill("{email}")\n - fill("{password}")')

    monkeypatch.setattr(server, "page_login", page_login)
    resp = await client.post("/refresh", json=body, headers=HDR)
    assert resp.status_code == 502
    out = capsys.readouterr().out + resp.text
    assert "S3cr3t-pw-9" not in out and "mario.rossi@example.com" not in out
    assert "***" in resp.text


async def test_rejected_login_text_is_scrubbed(client, server, monkeypatch) -> None:
    body = {"email": "mario.rossi@example.com", "password": "S3cr3t-pw-9"}

    async def page_login(email, password):
        raise server.LoginRejected(f"Utente {email} non valido")

    monkeypatch.setattr(server, "page_login", page_login)
    resp = await client.post("/refresh", json=body, headers=HDR)
    assert resp.status_code == 403 and "mario.rossi" not in resp.text


async def test_shutdown_browser_closes_browser_then_stops_playwright(server) -> None:
    order = []

    class Pw:
        async def stop(self):
            order.append("pw")

    class Br:
        myacque_pw = Pw()

        async def close(self):
            order.append("browser")

    await server.shutdown_browser(Br())
    assert order == ["browser", "pw"]


def _downloads(context):
    return [u for u, _ in context.request.calls if "/download?code=" in u]


async def test_no_pdf_is_downloaded_unless_requested(server) -> None:
    context = FakeContext()
    data = await server.fetch_data(context, FakePage())
    assert _downloads(context) == []
    assert data["accounts"][0]["documents"] == []
    assert "documents" not in data  # not duplicated at the top level


async def test_pdf_of_new_invoices_is_downloaded_once(server) -> None:
    import base64

    context = FakeContext()
    data = await server.fetch_data(context, FakePage(), known=[])
    assert len(_downloads(context)) == 1
    # The link is sent as the portal's own script does: appended, not re-encoded.
    assert _downloads(context)[0].endswith("/download?code=%2Fdownload%3Fcode%3Dsecret")
    docs = data["accounts"][0]["documents"]
    assert docs[0]["invoice_number"] == "A2"
    assert base64.b64decode(docs[0]["data"]) == b"%PDF-1.4 fake"
    assert "secret" not in str(data)  # the link itself is never returned

    context = FakeContext()
    data = await server.fetch_data(context, FakePage(), known=["A2"])
    assert _downloads(context) == [] and data["accounts"][0]["documents"] == []


async def test_a_bad_pdf_never_breaks_the_refresh(server) -> None:
    context = FakeContext(pdf=b"<html>login</html>")
    data = await server.fetch_data(context, FakePage(), known=[])
    assert data["accounts"][0]["documents"] == []
    assert data["accounts"][0]["invoices"][0]["invoiceNumber"] == "A2"


def test_safe_name_matches_the_integration(server) -> None:
    from custom_components.myacque.api import safe_name

    for value in ("A2", "6026/011 001", "x:y*z", "ä-1"):
        assert server.safe_name(value) == safe_name(value)
