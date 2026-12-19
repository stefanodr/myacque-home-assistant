## MyAcque 0.2.0

### What's new
- **Invoice PDFs**: the PDF of each new invoice is saved in your media folder (`myacque/<contract>/<invoice>.pdf`) and linked from the *Last invoice* sensor (`pdf_media_content_id`, `pdf_file`). Open it from **Media → My media**.
- **`myacque_new_invoice` event**, fired when a new invoice appears (amount, due date, PDF location): handy for notifications. Example in the README.

### Upgrade
- Update the **MyAcque Browser Bridge** app to **0.3.0** (app store) for the PDFs. With the older app everything else keeps working.
- The files are saved in the media folder, not in `/config/www`, so they stay behind your Home Assistant login.

---

## MyAcque 0.2.0

### Novità
- **PDF delle fatture**: il PDF di ogni nuova fattura viene salvato nella cartella media (`myacque/<contratto>/<fattura>.pdf`) e indicato nel sensore *Ultima fattura* (`pdf_media_content_id`, `pdf_file`). Aprilo da **Media → I miei media**.
- **Evento `myacque_new_invoice`**, generato quando compare una nuova fattura (importo, scadenza, posizione del PDF): comodo per le notifiche. Esempio nel README.

### Aggiornamento
- Aggiorna l'app **MyAcque Browser Bridge** alla **0.3.0** (store delle app) per avere i PDF. Con l'app vecchia tutto il resto continua a funzionare.
- I file sono salvati nella cartella media, non in `/config/www`, quindi restano protetti dall'accesso a Home Assistant.
