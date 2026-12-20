# Changelog

## 0.4.0 — 2026-12-20

### Added
- **Two dashboard cards**, loaded automatically by the integration (no resource to add): `custom:myacque-billing-card` (balance, last invoice, due date with days left, *Open PDF* button, other unpaid invoices) and `custom:myacque-readings-card` (latest reading, chart of the readings and differences between them). Italian and English, light and dark themes.
- WebSocket command `myacque/summary`, used by the cards.

### Notes
- The integration now depends on the `frontend` and `websocket_api` components (always present in Home Assistant).

## 0.3.1 — 2026-12-20

### Changed
- Blueprint: the self-reading reminder can now be set to the **last day of every month** (day of the month = 0). Re-import the blueprint to get it.

## 0.3.0 — 2026-12-20

### Added
- **Blueprint** `blueprints/automation/myacque/invoice_alerts.yaml`: push notifications on your phone for a new invoice (tapping opens the PDF), a due date reminder (by default the day before, configurable) and an optional self-reading reminder. It only notifies; it never submits readings or payments. PDF files cannot be attached to a notification (iOS and Android do not allow it).
- `history` attribute on the *Meter reading* sensor: the readings of the last year (date, value, type), newest first.

### Notes
- The integration does not read the portal's self-reading window; the reminder uses the day of the month you choose.

## 0.2.1 — 2026-12-19

### Fixed
- The invoice PDF could not be opened: the Home Assistant media browser only lists audio, video and images, so the PDFs saved in the media folder were invisible and the `pdf_media_content_id` attribute led nowhere. It is replaced by **`pdf_url`**, a signed link served by the integration (login or signature required, never public). The event carries it too.
- The integration now depends on the `http` component (always present in Home Assistant).

## 0.2.0 — 2026-12-19

### Added
- **Invoice PDFs**: the PDF of each new invoice is saved in the media folder (`myacque/<contract>/<invoice>.pdf`) and linked from the *Last invoice* sensor (`pdf_media_content_id`, `pdf_file`). Needs the MyAcque Browser Bridge app 0.3.0 or newer; with an older app everything else keeps working.
- **`myacque_new_invoice` event**, fired when a new invoice appears, with amount, due date and the PDF location. See the README for an example notification.

### Notes
- Only the newest invoices without a saved PDF are downloaded (up to three per contract and refresh); a failed download never affects the other data. The files are not placed in `/config/www`.

### MyAcque Browser Bridge 0.3.0
- New optional request field `pdf_known`; the app downloads the PDF of invoices not listed there and returns it per contract in `documents`. Best effort: errors are logged without the download link.

## 0.1.1 — 2026-12-19

### Added
- "Reconfigure" option: change the bridge address and API token without removing the integration (for example after reinstalling the MyAcque Browser Bridge app from the app store, which changes its address). Only the bridge is checked; no portal login is made.

### Changed
- The default bridge address is now `http://f82ae9ee-myacque-browser:8099`, the one the app gets when installed from this repository's app store. README and app docs explain how to find the host name if it differs.

## 0.1.0 — 2026-12-19

### Added
- Initial release of the integration. It reads the Acque SpA customer area through the **MyAcque Browser Bridge** app (0.2.0 or newer), which signs in with a real browser and signs out again. Read-only.
- One device per contract with sensors: outstanding balance, overdue balance, last invoice (amount, due date, status), meter reading, last actual reading, last reading date, contract status.
- "Unpaid invoices" binary sensor.
- Config flow with bridge address and token, re-authentication flow, update interval option (1–24 h), diagnostics with redaction.
- English and Italian translations.

### MyAcque Browser Bridge 0.2.0 (stable)
- First stable release of the bridge app; includes all fixes from the 0.2.0 betas (cookie banner, sign-in detection, Playwright lifetime).

### MyAcque Browser Bridge 0.2.0-beta.7
- Fixed the "Target page, context or browser has been closed" error: Playwright was stopped as soon as sign-in finished, so reading the data found everything closed. It now stays running until the request ends. Removed the beta.6 debug output.

### MyAcque Browser Bridge 0.2.0-beta.6
- Waits for the private area to load after sign-in before reading data; lighter Chromium (no images, fonts or media; one renderer process; JS memory cap); Chromium messages and browser state in the app log.

### MyAcque Browser Bridge 0.2.0-beta.5
- Fixed a successful sign-in being treated as a failure when the Gigya response body could no longer be read after the portal navigated; success is now also confirmed by navigation to the private area.

### MyAcque Browser Bridge 0.2.0-beta.4
- Diagnostic log lines (Chromium exit, page crash, navigations) and `--disable-gpu`, to investigate the browser closing right after sign-in.

### MyAcque Browser Bridge 0.2.0-beta.3
- Waits for the cookie banner (up to 8 s) and accepts it before signing in; if the sign-in click fails it retries and falls back to the Enter key; longer error log (credentials scrubbed).

### MyAcque Browser Bridge 0.2.0-beta.2
- Signs out of the portal after every request; credentials are scrubbed from error messages and logs; only the visible login fields are used.
- Recognizes login errors (wrong password, CAPTCHA) right away: HTTP 403 `login_rejected`.
- One request at a time; page `tid` tokens read like a browser does.
- Returns contract, readings and invoices (no personal data); constant-time token check; port no longer exposed on the LAN.

---

# Registro delle modifiche

## 0.4.0 — 20/12/2026

### Aggiunto
- **Due schede per la dashboard**, caricate automaticamente dall'integrazione (nessuna risorsa da aggiungere): `custom:myacque-billing-card` (saldo, ultima fattura, scadenza con i giorni rimasti, pulsante *Apri PDF*, altre fatture da pagare) e `custom:myacque-readings-card` (ultima lettura, grafico delle letture e differenze tra una e l'altra). In italiano e inglese, tema chiaro e scuro.
- Comando WebSocket `myacque/summary`, usato dalle schede.

### Note
- L'integrazione ora dipende dai componenti `frontend` e `websocket_api` (sempre presenti in Home Assistant).

## 0.3.1 — 20/12/2026

### Modificato
- Blueprint: il promemoria autolettura può ora essere impostato sull'**ultimo giorno di ogni mese** (giorno del mese = 0). Reimporta il blueprint per averlo.

## 0.3.0 — 20/12/2026

### Aggiunto
- **Blueprint** `blueprints/automation/myacque/invoice_alerts.yaml`: notifiche push sul cellulare per una nuova fattura (toccandola si apre il PDF), promemoria prima della scadenza (di default il giorno prima, configurabile) e promemoria facoltativo per l'autolettura. Avvisa soltanto: non invia mai autoletture né pagamenti. I PDF non si possono allegare a una notifica (iOS e Android non lo permettono).
- Attributo `history` sul sensore *Lettura contatore*: le letture dell'ultimo anno (data, valore, tipo), dalla più recente.

### Note
- L'integrazione non legge la finestra di autolettura del portale; il promemoria usa il giorno del mese che scegli.

## 0.2.1 — 19/12/2026

### Corretto
- Il PDF della fattura non si poteva aprire: il browser dei media di Home Assistant elenca solo audio, video e immagini, quindi i PDF salvati nella cartella media erano invisibili e l'attributo `pdf_media_content_id` non portava da nessuna parte. È sostituito da **`pdf_url`**, un link firmato servito dall'integrazione (serve l'accesso o la firma, mai pubblico). Lo include anche l'evento.
- L'integrazione ora dipende dal componente `http` (sempre presente in Home Assistant).

## 0.2.0 — 19/12/2026

### Aggiunto
- **PDF delle fatture**: il PDF di ogni nuova fattura viene salvato nella cartella media (`myacque/<contratto>/<fattura>.pdf`) e indicato nel sensore *Ultima fattura* (`pdf_media_content_id`, `pdf_file`). Serve l'app MyAcque Browser Bridge 0.3.0 o successiva; con un'app più vecchia tutto il resto continua a funzionare.
- **Evento `myacque_new_invoice`**, generato quando compare una nuova fattura, con importo, scadenza e posizione del PDF. Nel README c'è un esempio di notifica.

### Note
- Vengono scaricate solo le fatture più recenti senza PDF salvato (fino a tre per contratto a ogni aggiornamento); un download fallito non influisce sugli altri dati. I file non vengono messi in `/config/www`.

### MyAcque Browser Bridge 0.3.0
- Nuovo campo facoltativo `pdf_known` nella richiesta; l'app scarica il PDF delle fatture non elencate e lo restituisce per contratto in `documents`. Best effort: gli errori vengono registrati senza il link di download.

## 0.1.1 — 19/12/2026

### Aggiunto
- Voce "Riconfigura": permette di cambiare indirizzo e token API del bridge senza rimuovere l'integrazione (per esempio dopo aver reinstallato l'app MyAcque Browser Bridge dallo store, che ne cambia l'indirizzo). Viene controllato solo il bridge, senza accedere al portale.

### Modificato
- L'indirizzo predefinito del bridge è ora `http://f82ae9ee-myacque-browser:8099`, quello che l'app ottiene se installata dallo store di questo repository. README e documentazione dell'app spiegano come trovare il nome host se è diverso.

## 0.1.0 — 19/12/2026

### Aggiunto
- Prima versione dell'integrazione. Legge l'area clienti di Acque SpA tramite l'app **MyAcque Browser Bridge** (0.2.0 o successiva), che accede con un browser vero e si disconnette. Sola lettura.
- Un dispositivo per contratto con sensori: saldo da pagare, saldo scaduto, ultima fattura (importo, scadenza, stato), lettura contatore, ultima lettura reale, data ultima lettura, stato contratto.
- Sensore binario "Fatture non pagate".
- Configurazione con indirizzo e token del bridge, riautenticazione, opzione per l'intervallo di aggiornamento (1–24 h), diagnostica con dati oscurati.
- Traduzioni in inglese e italiano.

### MyAcque Browser Bridge 0.2.0-beta.2
- Si disconnette dal portale dopo ogni richiesta; le credenziali sono oscurate da errori e log; si usano solo i campi di accesso visibili.
- Riconosce subito gli errori di accesso (password errata, CAPTCHA): HTTP 403 `login_rejected`.
- Una richiesta alla volta; i token `tid` delle pagine letti come fa un browser.
- Restituisce contratto, letture e fatture (senza dati personali); confronto del token a tempo costante; porta non più esposta sulla rete locale.
