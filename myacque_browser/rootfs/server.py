import asyncio
import base64
import hmac
import json
import os
import re
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from playwright.async_api import async_playwright
from pydantic import BaseModel

VERSION = "0.3.0"
TOKEN = ""
BASE = "https://my.acque.net"
API = BASE + "/bin/acea-myacea"
PAGE_LOGIN = "/acque/login"
PAGE_HOME = "/acque/selfcare/privato"
PAGE_INVOICES = "/acque/selfcare/fatture"
PAGE_READINGS = "/acque/selfcare/dati-utenza/storico-letture"
PATH_CONTRACTS = (
    "/content/acea-myacea/acque/selfcare/privato/jcr:content/content-private-par/contracts_card"
)
PATH_BALANCE = "/content/acea-myacea/acque/selfcare/privato"
PATH_READINGS = "/content/acea-myacea/acque/selfcare/dati-utenza/storico-letture"
PATH_INVOICES = (
    "/content/acea-myacea/acque/selfcare/fatture/jcr:content/content-private-par/invoices_table"
)

# Campi restituiti all'integrazione: solo quelli necessari, niente dati personali
# (intestatario, indirizzo, codice fiscale, link di download).
CONTRACT_DROP = ("intestat", "indirizzo", "taxCode")
INVOICE_KEYS = (
    "total",
    "status",
    "docType",
    "issueDate",
    "expiryDate",
    "invoiceNumber",
    "residualToPay",
    "isPayable",
)
READING_KEYS = ("total", "readingDate", "readingType", "unitMeasure")

# Selettori: solo elementi visibili (vedi page_login).
ANY_USER = 'input[name="username"], input[name="loginID"]'
VISIBLE_USER = 'input[name="username"]:visible, input[name="loginID"]:visible'
VISIBLE_PASS = 'input[name="password"]:visible'
VISIBLE_SUBMIT = (
    'input[type="submit"]:visible, button[type="submit"]:visible, input.gigya-input-submit:visible'
)

# Un solo accesso alla volta: Chromium è pesante e il portale va trattato con garbo.
LOCK = asyncio.Lock()


def log(message):
    """Riga di log dell'app (mai password o token)."""
    print(f"[bridge] {message}", flush=True)


def scrub(text, *secrets):
    """Toglie le credenziali dai messaggi d'errore (Playwright riporta i valori passati a fill())."""
    text = str(text)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "***")
    return text


class Login(BaseModel):
    email: str
    password: str
    # Numeri (puliti con safe_name) delle fatture di cui l'integrazione ha già il PDF.
    # None = PDF non richiesti (integrazioni precedenti): il comportamento non cambia.
    pdf_known: list[str] | None = None


class LoginRejected(RuntimeError):
    """Il form di accesso ha mostrato un errore (password errata, CAPTCHA richiesto...)."""


def load_token():
    global TOKEN
    try:
        with open("/data/options.json") as f:
            TOKEN = json.load(f).get("api_token", "")
    except Exception:
        TOKEN = os.getenv("API_TOKEN", "")


@asynccontextmanager
async def lifespan(_app):
    load_token()
    yield


app = FastAPI(title="MyAcque Browser Bridge", version=VERSION, lifespan=lifespan)


def auth(value):
    expected = f"Bearer {TOKEN}"
    if not TOKEN or not hmac.compare_digest(value.encode(), expected.encode()):
        raise HTTPException(401, "API token non valido")


def find_tid(html, endpoint, must_contain=None):
    """Cerca nella pagina il token `tid` che il server mette negli attributi data-url."""
    pattern = re.escape(endpoint) + r"\?tid=([0-9a-f]{32})([^\"']*)"
    found = []
    for tid, tail in re.findall(pattern, html):
        if must_contain is None or must_contain in tail:
            found.append(tid)
    return found


async def click_cookie_button(page):
    """Clicca il pulsante esplicito "Accetta tutti" del banner cookie, se visibile.

    Non modifica le preferenze e non sceglie opzioni diverse da "accetta tutti".
    """
    for frame in list(page.frames):
        try:
            # Pulsante standard di OneTrust (il gestore di consenso del portale).
            standard = frame.locator("#onetrust-accept-btn-handler")
            if await standard.count() and await standard.first.is_visible():
                await standard.first.click(timeout=5000)
                return True
            candidates = frame.locator("button, a, input[type='button'], input[type='submit']")
            for index in range(min(await candidates.count(), 60)):
                item = candidates.nth(index)
                label = " ".join(
                    [
                        (await item.inner_text()).strip(),
                        (await item.get_attribute("aria-label") or "").strip(),
                        (await item.get_attribute("value") or "").strip(),
                    ]
                ).lower()
                if "accetta tutti" in label and await item.is_visible():
                    await item.click(timeout=5000)
                    return True
        except Exception:
            continue
    return False


async def accept_cookies(page, wait_ms=0):
    """Accetta il banner cookie; con wait_ms aspetta che compaia (carica in ritardo)."""
    for _ in range(max(1, wait_ms // 500)):
        if await click_cookie_button(page):
            await page.wait_for_timeout(1000)
            return True
        await page.wait_for_timeout(500)
    return False


async def page_login(email, password):
    # Playwright deve restare avviato finché non finiamo di leggere i dati: lo fermiamo
    # in shutdown_browser(), non qui (con "async with" si fermerebbe al return).
    pw = await async_playwright().start()
    try:
        browser, context, page = await _login_with(pw, email, password)
    except BaseException:
        await pw.stop()
        raise
    browser.myacque_pw = pw
    return browser, context, page


async def shutdown_browser(browser):
    """Chiude Chromium e poi ferma il driver Playwright."""
    try:
        await browser.close()
    except Exception:
        pass
    pw = getattr(browser, "myacque_pw", None)
    if pw is not None:
        try:
            await pw.stop()
        except Exception:
            pass


async def _login_with(p, email, password):
    browser = await p.chromium.launch(
        headless=True,
        executable_path="/usr/bin/chromium",
        args=[
            "--no-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
            "--disable-extensions",
            "--disable-background-networking",
            "--renderer-process-limit=1",
            "--js-flags=--max-old-space-size=256",
        ],
    )
    context = await browser.new_context(locale="it-IT", timezone_id="Europe/Rome")
    page = await context.new_page()

    async def skip_heavy(route):
        # Immagini, font e video non servono ai dati: meno memoria usata.
        if route.request.resource_type in ("image", "media", "font"):
            await route.abort()
        else:
            await route.continue_()

    await context.route("**/*", skip_heavy)
    browser.on("disconnected", lambda *_: log("DIAGNOSI: il processo Chromium si è chiuso"))
    page.on("crash", lambda *_: log("DIAGNOSI: la pagina è andata in crash (memoria insufficiente?)"))
    page.on("close", lambda *_: log("DIAGNOSI: la pagina è stata chiusa"))
    bridge_ok = asyncio.get_running_loop().create_future()
    # Evita l'avviso "exception was never retrieved" se il risultato non viene letto.
    bridge_ok.add_done_callback(lambda f: f.cancelled() or f.exception())

    async def watch_response(response):
        if "/bin/gigya/login/j_gigya_login" in response.url:
            try:
                body = await response.json()
            except Exception:
                # Dopo l'accesso il portale naviga subito: il corpo della risposta
                # può non essere più leggibile. Non è un errore: l'esito lo conferma
                # la navigazione verso l'area riservata (on_navigated).
                return
            if body.get("authenticated") == "true" and not bridge_ok.done():
                bridge_ok.set_result(True)
            elif body.get("authenticated") != "true" and not bridge_ok.done():
                bridge_ok.set_exception(
                    RuntimeError("MyAcque ha rifiutato il collegamento Gigya")
                )

    def on_navigated(frame):
        if frame != page.main_frame:
            return
        log(f"navigazione: {frame.url.split('?')[0][:100]}")
        if "/acque/selfcare/" in frame.url and not bridge_ok.done():
            bridge_ok.set_result(True)

    page.on("framenavigated", on_navigated)
    page.on("response", watch_response)
    try:
        await page.goto(BASE + PAGE_LOGIN, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)

        # Il banner cookie (OneTrust) compare con qualche secondo di ritardo e,
        # finché è aperto, copre la pagina e blocca i click: lo aspettiamo.
        cookie_accepted = await accept_cookies(page, wait_ms=8000)
        log(f"pagina di login caricata; cookie accettati: {cookie_accepted}")

        # Lo screen-set di Gigya contiene molte form (login, registrazione, reset
        # password...) ma solo quella dello schermo attivo è visibile: selezioniamo
        # sempre e solo i campi VISIBILI, altrimenti `.first` può pescarne uno nascosto.
        login_frame = None
        for _ in range(60):
            for frame in page.frames:
                try:
                    if (
                        await frame.locator(VISIBLE_USER).count()
                        and await frame.locator(VISIBLE_PASS).count()
                    ):
                        login_frame = frame
                        break
                except Exception:
                    pass
            if login_frame:
                break
            await page.wait_for_timeout(500)
        if not login_frame:
            frame_info = []
            for frame in page.frames:
                try:
                    frame_info.append(
                        {
                            "url": frame.url[:120],
                            "username_totali": await frame.locator(ANY_USER).count(),
                            "username_visibili": await frame.locator(VISIBLE_USER).count(),
                            "password_visibili": await frame.locator(VISIBLE_PASS).count(),
                        }
                    )
                except Exception:
                    frame_info.append({"url": frame.url[:120], "errore": True})
            raise RuntimeError(
                "Form di accesso visibile non trovato. "
                f"Cookie accettati automaticamente: {cookie_accepted}. Frame: {frame_info}"
            )
        log("form di accesso visibile trovato")
        await login_frame.locator(VISIBLE_USER).first.fill(email)
        await login_frame.locator(VISIBLE_PASS).first.fill(password)
        submit = login_frame.locator(VISIBLE_SUBMIT)
        if await submit.count() == 0:
            raise RuntimeError("Campi di accesso trovati, ma pulsante di invio visibile non trovato")
        try:
            await submit.first.click(timeout=10000)
        except Exception as click_error:
            # Probabile banner cookie arrivato tardi o altro elemento sopra il pulsante.
            log(f"click su ACCEDI non riuscito: {scrub(click_error, email, password)[-700:]}")
            cookie_accepted = await accept_cookies(page, wait_ms=1000) or cookie_accepted
            try:
                await submit.first.click(timeout=10000)
            except Exception:
                # Ultima possibilità: Invio nel campo password, come farebbe un utente.
                log("secondo click non riuscito; provo con il tasto Invio")
                await login_frame.locator(VISIBLE_PASS).first.press("Enter")
        log(f"credenziali inviate; cookie accettati: {cookie_accepted}; attendo l'esito")

        # Aspetta l'esito: o il portale conferma l'accesso, oppure Gigya mostra
        # un messaggio di errore nel form (classe standard gigya-error-msg-active).
        async def wait_form_error():
            while True:
                for frame in page.frames:
                    try:
                        loc = frame.locator(".gigya-error-msg-active")
                        for i in range(min(await loc.count(), 5)):
                            text = (await loc.nth(i).inner_text()).strip()
                            if text:
                                return text
                    except Exception:
                        pass
                await page.wait_for_timeout(500)

        error_task = asyncio.ensure_future(wait_form_error())
        try:
            done, _ = await asyncio.wait(
                {bridge_ok, error_task}, timeout=100, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            error_task.cancel()
        if bridge_ok in done:
            bridge_ok.result()
        elif error_task in done:
            raise LoginRejected(error_task.result())
        else:
            raise RuntimeError(
                "Gigya non ha completato l'autenticazione entro 100 secondi "
                "(possibile challenge reCAPTCHA, blocco di sicurezza o password errata)."
            )
        # La callback ufficiale MyAcque ricarica la pagina dopo il bridge.
        log("accesso riuscito; attendo l'area riservata")
        try:
            await page.wait_for_url("**/acque/selfcare/**", timeout=20000)
            await page.wait_for_load_state("domcontentloaded", timeout=20000)
        except Exception as e:
            log(f"area riservata non confermata: {scrub(e, email, password)[:200]}")
        log(f"pagina attuale: {page.url.split('?')[0][:100]}; browser attivo: {browser.is_connected()}")
        await page.wait_for_timeout(1200)
        return browser, context, page
    except Exception:
        await browser.close()
        raise


PDF_PER_CONTRACT = 3  # fatture più recenti senza PDF scaricate a ogni richiesta
PDF_MAX_BYTES = 8 * 1024 * 1024


def safe_name(value):
    """Nome sicuro per un file: lo stesso criterio è usato dall'integrazione."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(value))


async def download_invoice_pdf(req, link):
    """Scarica il PDF di una fattura come fa il pulsante "Scarica" del portale.

    Best effort: in caso di problemi restituisce None, senza rompere la lettura dei dati.
    Il link contiene identificativi del contratto: non viene mai scritto nei log.
    """
    try:
        r = await req.get(
            API + "/download?code=" + str(link),
            headers={"Accept": "application/pdf,*/*", "Referer": BASE + "/acque/selfcare/fatture"},
        )
        if not r.ok:
            log(f"download PDF non riuscito: HTTP {r.status}")
            return None
        body = await r.body()
        if not body.startswith(b"%PDF") or len(body) > PDF_MAX_BYTES:
            log(f"download PDF scartato: non è un PDF valido ({len(body)} byte)")
            return None
        return body
    except Exception as e:
        log(f"download PDF non riuscito: {type(e).__name__}")
        return None


async def fetch_data(context, page, known=None):
    req = context.request
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": BASE + "/acque/selfcare/utenze",
    }

    async def get(path, params):
        r = await req.get(API + path, params=params, headers=headers)
        if not r.ok:
            raise RuntimeError(f"API MyAcque {path}: HTTP {r.status}")
        return await r.json()

    async def tids(url_path, endpoint, must_contain=None):
        """Apre la pagina come farebbe l'utente e ne legge i tid; in mancanza, ne genera uno."""
        try:
            await page.goto(BASE + url_path, wait_until="domcontentloaded", timeout=45000)
            html = await page.content()
            found = find_tid(html, endpoint, must_contain)
        except Exception:
            found = []
        return found or [uuid.uuid4().hex]

    home_utenze = await tids(PAGE_HOME, "/bin/acea-myacea/utenze")
    # La stessa pagina contiene anche il tid per il saldo (due modelli, ne risponde uno).
    try:
        html_home = await page.content()
    except Exception:
        html_home = ""
    saldo_tids = find_tid(html_home, "/bin/acea-myacea/invoicesAndBalance", "saldo=on") or [
        uuid.uuid4().hex
    ]

    contracts = await get("/utenze", {"tid": home_utenze[0], "op": "hp", "path": PATH_CONTRACTS})
    rows = contracts.get("data", [])
    if not rows:
        raise RuntimeError("Nessuna utenza restituita dal portale")
    clean = lambda c: {k: v for k, v in c.items() if k not in CONTRACT_DROP}
    result = {"contracts": [clean(c) for c in rows], "accounts": []}
    for c in rows:
        pk = str(c["contractPk"])
        balance = None
        for tid in saldo_tids:
            try:
                balance = await get(
                    "/invoicesAndBalance",
                    {"tid": tid, "saldo": "on", "contractPk": pk, "path": PATH_BALANCE},
                )
            except RuntimeError:
                balance = None
                continue
            if balance.get("result") == "OK":
                break
        await page.goto(
            BASE + f"{PAGE_READINGS}?contractPk={pk}", wait_until="domcontentloaded", timeout=45000
        )
        readings = await get(
            "/readingsHistory", {"path": PATH_READINGS, "contractPk": pk, "rangeDate": "12"}
        )
        inv_tid = (
            await tids(
                f"{PAGE_INVOICES}?contractPk={pk}",
                "/bin/acea-myacea/invoicesAndBalance",
                "invoices_table",
            )
        )[0]
        invoices = await get(
            "/invoicesAndBalance",
            {"tid": inv_tid, "path": PATH_INVOICES, "contractPk": pk, "rangeDate": "-1"},
        )
        b = (balance or {}).get("body", {})
        rd = readings.get("body", {}).get("readings", [])
        inv = invoices.get("body", {}).get("invoices", [])
        documents = []
        if known is not None:
            have = {safe_name(k) for k in known}
            for x in inv[:PDF_PER_CONTRACT]:
                number = str(x.get("invoiceNumber") or "")
                if not number or not x.get("documentLink") or safe_name(number) in have:
                    continue
                pdf = await download_invoice_pdf(req, x["documentLink"])
                if pdf:
                    documents.append(
                        {"invoice_number": number, "data": base64.b64encode(pdf).decode()}
                    )
            if documents:
                log(f"PDF scaricati: {len(documents)}")
        last_r = rd[0] if rd else {}
        last_i = inv[0] if inv else {}
        unpaid = [x for x in inv if str(x.get("status", "")).lower() not in ("pagata", "paid")]
        result["accounts"].append(
            {
                "alias": c.get("alias", "Utenza"),
                "contract_pk": pk,
                "balance": b.get("balance"),
                "expired_balance": b.get("expiredBalance"),
                "not_expired_balance": b.get("nonExpiredBalance"),
                "last_reading": float(last_r["total"]) if last_r.get("total") is not None else None,
                "last_reading_date": last_r.get("readingDate"),
                "last_reading_type": last_r.get("readingType"),
                "meter_serial": readings.get("body", {}).get("meterSerialNumber"),
                "last_invoice_amount": last_i.get("total"),
                "last_invoice_date": last_i.get("issueDate"),
                "unpaid_invoices": len(unpaid),
                "invoice_count": len(inv),
                # Dati di dettaglio per l'integrazione (v0.2.0).
                "contract": clean(c),
                "readings": [{k: x.get(k) for k in READING_KEYS} for x in rd],
                "invoices": [{k: x.get(k) for k in INVOICE_KEYS} for x in inv],
                "documents": documents,
            }
        )
    # Compatibilità con le versioni precedenti: i campi della prima utenza anche al livello superiore.
    if result["accounts"]:
        result.update(result["accounts"][0])
        result.pop("documents", None)  # i PDF restano solo dentro ogni utenza
    return result


async def portal_logout(context, page):
    """Chiude la sessione sul portale come fa il pulsante "Esci" (best effort)."""
    try:
        r = await context.request.get(
            BASE + "/libs/granite/csrf/token.json", headers={"X-Requested-With": "XMLHttpRequest"}
        )
        token = (await r.json()).get("token", "") if r.ok else ""
        await context.request.post(
            API + "/logout",
            params={"path": PATH_BALANCE},
            headers={"CSRF-Token": token, "Origin": BASE, "X-Requested-With": "XMLHttpRequest"},
        )
        # La pagina di accesso chiude a sua volta la sessione Gigya.
        await page.goto(BASE + PAGE_LOGIN, wait_until="domcontentloaded", timeout=20000)
        await page.wait_for_timeout(1500)
    except Exception:
        pass


@app.get("/health")
async def health(authorization: str = Header(default="")):
    auth(authorization)
    return {"ok": True, "service": "myacque-browser-bridge", "version": VERSION}


@app.post("/refresh")
async def refresh(payload: Login, authorization: str = Header(default="")):
    auth(authorization)
    async with LOCK:
        browser = context = page = None
        try:
            browser, context, page = await page_login(payload.email, payload.password)
            return await fetch_data(context, page, payload.pdf_known)
        except LoginRejected as e:
            log(f"login rifiutato dal form: {scrub(e, payload.email, payload.password)[:200]}")
            # 403: il portale ha rifiutato le credenziali (401 è riservato al token dell'API).
            raise HTTPException(
                403, f"login_rejected: {scrub(e, payload.email, payload.password)}"
            ) from e
        except Exception as e:
            message = scrub(e, payload.email, payload.password)
            if browser is not None:
                try:
                    log(f"browser attivo al momento dell'errore: {browser.is_connected()}")
                except Exception:
                    pass
            log(f"refresh fallito: {message[:900]} [...] {message[-600:] if len(message) > 1500 else message[900:]}")
            raise HTTPException(502, message) from e
        finally:
            if context is not None:
                await portal_logout(context, page)
            if browser:
                await shutdown_browser(browser)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8099)
