## MyAcque 0.1.0

First release of the unofficial, read-only Home Assistant integration for the Acque SpA customer area (my.acque.net).

### What's new
- Reads the portal through the **MyAcque Browser Bridge** app (included in this repository, version 0.2.0 or newer): a real Chromium signs in on the official page, reads the data and signs out.
- One device per contract: outstanding and overdue balance, last invoice (amount, due date, status), meter reading (usable in the Energy dashboard), last actual reading and its date, contract status.
- "Unpaid invoices" binary sensor.
- Config flow with bridge address and token, re-authentication, update interval option (1–24 h), redacted diagnostics.
- English and Italian translations.

### Known limitation
The portal's login uses an invisible reCAPTCHA. The bridge uses a real browser and does not try to bypass or fake anything, so a login can still be rejected; the integration then reports it clearly. See the README, section "CAPTCHA".

---

## MyAcque 0.1.0

Prima versione dell'integrazione Home Assistant non ufficiale, in sola lettura, per l'area clienti di Acque SpA (my.acque.net).

### Novità
- Legge il portale tramite l'app **MyAcque Browser Bridge** (inclusa in questo repository, versione 0.2.0 o successiva): un vero Chromium accede sulla pagina ufficiale, legge i dati e si disconnette.
- Un dispositivo per contratto: saldo da pagare e scaduto, ultima fattura (importo, scadenza, stato), lettura contatore (utilizzabile nella dashboard Energia), ultima lettura reale e relativa data, stato contratto.
- Sensore binario "Fatture non pagate".
- Configurazione con indirizzo e token del bridge, riautenticazione, opzione per l'intervallo di aggiornamento (1–24 h), diagnostica con dati oscurati.
- Traduzioni in inglese e italiano.

### Limite noto
L'accesso al portale usa un reCAPTCHA invisibile. Il bridge usa un browser vero e non cerca di aggirare né falsificare nulla, quindi l'accesso può ancora essere rifiutato; l'integrazione lo segnala con chiarezza. Vedi il README, sezione "CAPTCHA".
