## MyAcque 0.2.1

### Fixed
- **Invoice PDFs can now be opened.** The Home Assistant media browser only lists audio, video and images, so the saved PDFs were invisible there and the `pdf_media_content_id` attribute did not work. It is replaced by **`pdf_url`** on the *Last invoice* sensor (and in the `myacque_new_invoice` event): a signed link served by the integration. It needs your Home Assistant login or the signature, so it is never public, and it is renewed at every update.
- The PDFs themselves are still in your media folder (`myacque/<contract>/<invoice>.pdf`); you can see them with File editor, Samba or SSH.

---

## MyAcque 0.2.1

### Corretto
- **Ora i PDF delle fatture si aprono.** Il browser dei media di Home Assistant elenca solo audio, video e immagini, quindi i PDF salvati non comparivano e l'attributo `pdf_media_content_id` non funzionava. È sostituito da **`pdf_url`** sul sensore *Ultima fattura* (e nell'evento `myacque_new_invoice`): un link firmato servito dall'integrazione. Serve l'accesso a Home Assistant o la firma, quindi non è mai pubblico, ed è rinnovato a ogni aggiornamento.
- I PDF restano nella cartella media (`myacque/<contratto>/<fattura>.pdf`); li vedi con File editor, Samba o SSH.
