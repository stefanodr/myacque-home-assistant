# MyAcque per Home Assistant

<img src="custom_components/myacque/brand/logo.png" alt="Acque" height="60">

[🇬🇧 English](README.en.md)

Integrazione [Home Assistant](https://www.home-assistant.io/) in sola lettura per l'area clienti di **Acque SpA** ([my.acque.net](https://my.acque.net)). Mostra saldo, fatture e letture del contatore, così puoi creare automazioni e notifiche (nuova fattura, scadenza, nuova lettura) e alimentare la sezione Acqua della dashboard Energia.

> **Non ufficiale.** Il progetto non è affiliato, approvato né supportato da Acque SpA. Legge solo dati che vedresti comunque accedendo al sito.

> Il logo è un marchio di Acque SpA ed è usato qui solo per identificare il servizio con cui l'integrazione comunica.

## Come funziona

L'accesso al portale è protetto da un reCAPTCHA invisibile di Google, quindi un login HTTP semplice da Home Assistant viene rifiutato. Questo repository ha perciò **due parti**:

1. **MyAcque Browser Bridge** — un'app (add-on) di Home Assistant che apre un vero Chromium sulla pagina di login ufficiale, accede con le tue credenziali, legge i dati e **si disconnette**.
2. **MyAcque** — l'integrazione, che chiede i dati all'app e crea le entità.

## Requisiti

- Home Assistant OS o Supervised (servono le app), solo **amd64**.
- Circa mezzo gigabyte di RAM libera durante un aggiornamento (da pochi secondi a un minuto, ogni qualche ora).

## Installazione

### 1. L'app (MyAcque Browser Bridge)

1. **Impostazioni → App → Store delle app** → ⋮ → **Repository**, aggiungi `https://github.com/stefanodr/myacque-home-assistant`.
2. Installa **MyAcque Browser Bridge**.
3. Nella **Configurazione** imposta `api_token` con una stringa lunga e casuale, poi **Avvia** l'app (abilita *Avvio all'avvio*).

### 2. L'integrazione

**Con HACS (consigliato):**

1. Apri **HACS** e cerca **MyAcque**.
2. Premi **Scarica** e riavvia Home Assistant.

**Repository personalizzato (alternativa):** in **HACS** ⋮ → **Repository personalizzati**, aggiungi `https://github.com/stefanodr/myacque-home-assistant` con tipo **Integrazione**, scarica **MyAcque** e riavvia.

**Manuale:** copia `custom_components/myacque` nella cartella `custom_components` e riavvia.

### 3. Aggiungila

**Impostazioni → Dispositivi e servizi → Aggiungi integrazione → MyAcque**, e inserisci:

- e-mail e password che usi su my.acque.net;
- l'indirizzo del bridge (predefinito `http://f82ae9ee-myacque-browser:8099`). La parte `f82ae9ee` deriva dall'indirizzo del repository, quindi è uguale per tutti quelli che installano l'app da questo repository; se la connessione fallisce, apri la scheda **Info** dell'app, leggi il **nome host** e usa `http://<nome host>:8099`;
- l'`api_token` impostato nell'app.

Il primo controllo esegue un accesso vero e può richiedere fino a uno o due minuti. Subito dopo la configurazione esegue un altro accesso per caricare i dati.

**Hai cambiato o reinstallato l'app?** Usa ⋮ → **Riconfigura** sull'integrazione per cambiare indirizzo e token del bridge senza rimuoverla.

**Opzioni** (⚙ sull'integrazione): intervallo di aggiornamento, da 1 a 24 ore (predefinito 6). Fatture e letture cambiano raramente; ogni aggiornamento è un vero accesso al portale, quindi non interrogare spesso.

## Cosa ottieni (per ogni contratto)

| Entità | Descrizione |
| --- | --- |
| Saldo da pagare | Importo attualmente dovuto (EUR) |
| Saldo scaduto | Parte del saldo con scadenza già passata (EUR) |
| Ultima fattura | Importo dell'ultima fattura; attributi: numero, tipo, stato, data di emissione e scadenza, residuo |
| Scadenza ultima fattura | Data di scadenza dell'ultima fattura |
| Stato ultima fattura | Testo di stato del portale (es. "Pagata") |
| Lettura contatore | Ultima lettura in m³ (reale o stimata), `total_increasing`, utilizzabile nella dashboard Energia; attributi: data, tipo, matricola |
| Ultima lettura reale | Ultima lettura effettuata da un operatore o autolettura |
| Data ultima lettura | Data dell'ultima lettura |
| Stato contratto | Diagnostica: stato, numero contratto, categoria, tariffa |
| Fatture non pagate | Sensore binario "problema": acceso se resta qualcosa da pagare; elenca le fatture non pagate |

## PDF delle fatture ed evento "nuova fattura"

Con l'app **0.3.0 o successiva**, il PDF di ogni nuova fattura (la bolletta sintetica) viene scaricato dall'app, salvato dall'integrazione nella tua **cartella media** (`myacque/<contratto>/<numero fattura>.pdf`) e collegato al sensore *Ultima fattura*:

- `pdf_url` — un link che apre il PDF nel browser (valido per un tempo limitato e rinnovato a ogni aggiornamento);
- `pdf_file` — il percorso del file sul computer di Home Assistant.

Esempio per una dashboard (card Markdown): `[Apri la fattura]({{ state_attr('sensor.casa_ultima_fattura', 'pdf_url') }})`. Usa il nome della tua entità.

I file sono serviti dall'integrazione e richiedono l'accesso a Home Assistant o quel link firmato, quindi non sono mai pubblici. Il **browser dei media di Home Assistant non li mostra**: elenca solo audio, video e immagini. Guarda nella cartella stessa (File editor, Samba, SSH).

Vengono scaricate solo le fatture più recenti senza PDF salvato (fino a tre per contratto a ogni aggiornamento), e un download fallito non influisce sugli altri dati. Non vanno in `/config/www`. Contengono dati personali: puoi cancellarli dalla cartella media quando vuoi.

Quando compare una nuova fattura viene generato l'evento `myacque_new_invoice` (non all'avvio, per non annunciare le fatture vecchie). Esempio di automazione:

```yaml
triggers:
  - trigger: event
    event_type: myacque_new_invoice
actions:
  - action: notify.notify
    data:
      title: "Nuova bolletta acqua"
      message: "{{ trigger.event.data.amount }} EUR, scadenza {{ trigger.event.data.due_date }}"
```

Dati dell'evento: `contract`, `contract_pk`, `invoice_number`, `amount`, `status`, `issue_date`, `due_date` e, se il PDF è stato salvato, `pdf_file` e `pdf_url`.

## Schede per la dashboard

L'integrazione porta con sé due schede, già disponibili dopo l'aggiornamento (senza aggiungere risorse; se non le vedi, ricarica la pagina con Ctrl+F5):

```yaml
type: custom:myacque-billing-card   # Bolletta acqua: saldo, ultima fattura, scadenza e PDF
title: Bolletta acqua               # facoltativo
```

```yaml
type: custom:myacque-readings-card  # Letture acqua: ultima lettura, grafico e differenze
title: Letture acqua                # facoltativo
months: 12                          # mesi mostrati nel grafico (0 = tutti)
rows: 6                             # righe dello storico
```

Opzioni comuni (tutte facoltative): `entry` (ID della voce di configurazione, se ne hai più di una), `contract` (numero del contratto, per mostrarne uno solo). La scheda *Bolletta* ha anche `show_unpaid: false` per nascondere l'elenco delle altre fatture da pagare. Si trovano anche nel selettore delle schede ("MyAcque").

Il pulsante **Apri PDF** usa lo stesso link firmato di `pdf_url`. La scheda *Letture* mostra le letture del fornitore e le autoletture, non un consumo mensile.

## Blueprint: notifiche su cellulare

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fstefanodr%2Fmyacque-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmyacque%2Finvoice_alerts.yaml)

Il blueprint `blueprints/automation/myacque/invoice_alerts.yaml` crea un'automazione con tre avvisi push (Home Assistant 2024.10 o successivo). Importalo con il pulsante sopra, poi **Impostazioni → Automazioni → Crea → Usa un blueprint**.

1. **Nuova fattura** — importo e scadenza; toccando la notifica si apre il PDF (`pdf_url`).
2. **Promemoria scadenza** — solo se ci sono fatture da pagare; di default il giorno prima alle 9:00, con giorni e ora a scelta (0 = il giorno stesso).
3. **Promemoria autolettura** (disattivato di default) — nel giorno del mese che scegli (0 = l'ultimo giorno del mese), solo se l'ultima lettura reale è più vecchia del numero di giorni indicato; toccando la notifica si apre la pagina autolettura del portale.

Dove sono i limiti:
- **Il PDF non può essere allegato** alla notifica: iOS e Android non permettono allegati PDF. Si apre toccandola, e come si comporta dipende dall'app (su Android il PDF può essere scaricato invece di essere mostrato).
- L'integrazione **non legge la finestra di autolettura del portale**: il giorno lo scegli tu, in base alla bolletta o alla pagina autolettura del sito.
- Il blueprint **non invia mai** autoletture né pagamenti: avvisa soltanto.

## Storico delle letture

Il sensore *Lettura contatore* ha l'attributo `history` con le letture dell'ultimo anno (data, valore, tipo `actual` o `estimated`), dalla più recente. Sono autoletture e letture occasionali del fornitore, non un consumo mensile.

## CAPTCHA

L'accesso al portale usa un reCAPTCHA v3 invisibile, che valuta quanto un visitatore somigli a una persona. Il bridge **non** cerca di risolvere né di falsificare nulla: usa un browser vero, sulla pagina ufficiale, ed è lo script del sito a produrre il token. Non usa plugin "stealth" né imita comportamenti umani.

Il successo quindi non è garantito. Se il portale o Google rifiutano l'accesso, l'integrazione lo dice (*"Il portale ha richiesto un CAPTCHA…"* oppure *"L'accesso al portale non si è completato…"*) e da qui non si può fare altro. Apri una issue con le righe rilevanti del log dell'app (senza credenziali).

Una password rifiutata ferma subito gli aggiornamenti e avvia la riautenticazione. Lo stesso fanno tre accessi di fila falliti senza un motivo chiaro, così una password sbagliata non continua a colpire il portale.

## Privacy e sicurezza

- La password del portale è salvata nella config entry di Home Assistant, come per ogni integrazione che accede a un servizio cloud, e viene inviata all'app sulla rete interna di Home Assistant (HTTP semplice, non esce dal sistema). La porta dell'app **non** è esposta sulla rete locale per impostazione predefinita.
- L'app restituisce solo i campi che servono all'integrazione: niente nome, indirizzo o codice fiscale.
- Il download della diagnostica oscura e-mail, password, indirizzo/token del bridge e identificativi dei contratti.
- L'integrazione non chiama mai endpoint di pagamento, autolettura o modifica contrattuale.

## Risoluzione problemi

Controlla prima il **log dell'app** (Impostazioni → App → MyAcque Browser Bridge → Log). Per l'integrazione attiva il log di debug e apri una issue con le righe rilevanti (togli i dati personali):

```yaml
logger:
  logs:
    custom_components.myacque: debug
```

## Sviluppo

```bash
pip install -r requirements_test.txt
pytest
```

I test usano un bridge finto e un browser finto con dati sintetici; non serve un account reale.

## Licenza

MIT
