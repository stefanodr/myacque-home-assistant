## MyAcque 0.3.0

### What's new
- **Blueprint for phone notifications** (import button in the README): a new invoice (tap to open the PDF), a due date reminder (the day before by default, configurable) and an optional self-reading reminder. It only notifies; it never submits readings or payments.
- `history` attribute on the *Meter reading* sensor: the readings of the last year (date, value, type), newest first.

### Good to know
- iOS and Android cannot attach a PDF to a notification: the PDF opens when you tap it.
- The integration does not read the portal's self-reading window; the reminder uses the day of the month you choose.
- No new version of the MyAcque Browser Bridge app is needed.

---

## MyAcque 0.3.0

### Novità
- **Blueprint per le notifiche sul cellulare** (pulsante di importazione nel README): nuova fattura (toccandola si apre il PDF), promemoria prima della scadenza (di default il giorno prima, configurabile) e promemoria facoltativo per l'autolettura. Avvisa soltanto: non invia mai autoletture né pagamenti.
- Attributo `history` sul sensore *Lettura contatore*: le letture dell'ultimo anno (data, valore, tipo), dalla più recente.

### Da sapere
- iOS e Android non permettono di allegare un PDF a una notifica: il PDF si apre toccandola.
- L'integrazione non legge la finestra di autolettura del portale; il promemoria usa il giorno del mese che scegli.
- Non serve una nuova versione dell'app MyAcque Browser Bridge.
