# MyAcque Browser Bridge

**English** — Signs in to my.acque.net with a real Chromium on the official login page (the site's own script handles its invisible reCAPTCHA), reads contracts, balance, invoices and readings, signs out, and returns them to the MyAcque integration. Read-only.

1. Set a long random `api_token` in the app options and start the app.
2. In the MyAcque integration use the address `http://f82ae9ee-myacque-browser:8099` and the same token.

The port is not exposed on your network. API: `GET /health`, `POST /refresh` with `Authorization: Bearer <api_token>`.

**Italiano** — Accede a my.acque.net con un vero Chromium sulla pagina di login ufficiale (è lo script del sito a gestire il reCAPTCHA invisibile), legge contratti, saldo, fatture e letture, si disconnette e restituisce i dati all'integrazione MyAcque. Sola lettura.

1. Imposta un `api_token` lungo e casuale nelle opzioni dell'app e avviala.
2. Nell'integrazione MyAcque usa l'indirizzo `http://f82ae9ee-myacque-browser:8099` e lo stesso token.

La porta non è esposta sulla rete locale. API: `GET /health`, `POST /refresh` con `Authorization: Bearer <api_token>`.
