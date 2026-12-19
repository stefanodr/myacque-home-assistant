# Changelog

## 0.3.0

- Scarica i PDF delle fatture nuove (come il pulsante "Scarica Bolletta Sintetica" del portale) e li restituisce all'integrazione. Funziona solo se l'integrazione li richiede (campo `pdf_known`); fino a tre fatture per contratto a ogni richiesta, mai oltre 8 MB, solo file che iniziano con `%PDF`.
- Best effort: se il download fallisce, i dati normali vengono restituiti comunque. Il link di download, che contiene identificativi del contratto, non finisce mai nel log.

## 0.2.0

Prima versione stabile. Riassume le beta 0.2.0-beta.1 … beta.7: login con browser vero (Chromium headless) sul portale, attesa e accettazione del banner cookie, rilevamento degli errori del form, logout dal portale a ogni richiesta, credenziali rimosse da errori e log, una richiesta alla volta, dati di utenze, letture e fatture senza dati personali, e corretto l'arresto prematuro di Playwright dopo il login.

## 0.2.0-beta.7

- Corretto il vero motivo dell'errore "Target page, context or browser has been closed": Playwright veniva fermato non appena finiva il login, quindi la lettura dei dati trovava tutto chiuso. Ora resta attivo fino alla fine della richiesta e viene fermato insieme al browser.
- Rimossi i messaggi di debug `pw:browser` aggiunti nella beta.6.

## 0.2.0-beta.6

- Dopo l'accesso si attende che il portale arrivi sull'area riservata prima di leggere i dati (prima la lettura partiva mentre la pagina stava ancora navigando).
- Chromium più leggero: niente immagini, font e video; un solo processo di rendering; limite alla memoria di JavaScript.
- Il log dell'app include i messaggi del processo Chromium (`pw:browser`) e se il browser era ancora attivo quando è comparso l'errore.

## 0.2.0-beta.5

- Corretto: l'accesso riusciva ma veniva scambiato per un errore. Dopo il login il portale naviga subito verso l'area riservata e la risposta di Gigya non era più leggibile ("No resource with given identifier found"). Ora l'esito positivo è confermato anche dalla navigazione verso `/acque/selfcare/`.

## 0.2.0-beta.4

- Il click su ACCEDI e il cookie ora funzionano; dopo l'accesso Chromium risultava chiuso ("Target page, context or browser has been closed"). Aggiunte righe di diagnosi nel log (chiusura del processo, crash della pagina, navigazioni) e `--disable-gpu` per capire e ridurre la causa.

## 0.2.0-beta.3

- Corretto: il click su "ACCEDI" andava in timeout perché il banner cookie (OneTrust) compare con qualche secondo di ritardo e copre la pagina. Ora il banner viene atteso fino a 8 secondi e si preme "Accetta tutti".
- Se il click fallisce: si riprova ad accettare i cookie, si clicca di nuovo e, come ultima possibilità, si preme Invio nel campo password.
- Il log riporta la parte finale dell'errore di Playwright (quale elemento intercetta il click), senza credenziali.

## 0.2.0-beta.2

- Corretto: il form di accesso veniva cercato anche tra gli schermi nascosti dello screen-set di Gigya (registrazione, reset password...), con timeout "element is not visible". Ora si usano solo i campi visibili e, se non si trova il form, l'errore riporta quanti campi ci sono per frame.
- Righe di log dell'app sui passaggi del login (senza password né token).

## 0.2.0-beta.1

- Logout dal portale (come il pulsante "Esci") al termine di ogni richiesta.
- Errore del form di accesso (password errata, CAPTCHA richiesto) riconosciuto subito e restituito con HTTP 403 `login_rejected: <testo>`, invece di attendere 100 secondi.
- Una sola richiesta `/refresh` alla volta.
- Risposta arricchita: per ogni utenza `contract`, `readings` e `invoices` (solo i campi necessari, senza dati personali). I campi esistenti non cambiano.
- I token `tid` vengono letti dalle pagine del portale, come fa il browser; se mancano ne viene generato uno.
- Confronto del token API a tempo costante; avviso `on_event` eliminato (lifespan).
- Porta 8099 non più esposta sulla rete locale (l'integrazione usa il nome interno `local-myacque-browser`).
