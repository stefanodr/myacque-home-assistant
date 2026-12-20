# MyAcque for Home Assistant

<img src="custom_components/myacque/brand/logo.png" alt="Acque" height="60">

[🇮🇹 Italiano](README.md)

Read-only [Home Assistant](https://www.home-assistant.io/) integration for the customer area of **Acque SpA** ([my.acque.net](https://my.acque.net)). It shows your water balance, invoices and meter readings, so you can build automations and notifications (new invoice, payment due, new reading) and feed the Water section of the Energy dashboard.

> **Unofficial.** This project is not affiliated with, endorsed or supported by Acque SpA. It only reads data you can already see after signing in on the website.

> The logo is a trademark of Acque SpA and is used here only to identify the service this integration talks to.

## How it works

The portal's login is protected by an invisible Google reCAPTCHA, so a plain HTTP login from Home Assistant is rejected. This repository therefore has **two parts**:

1. **MyAcque Browser Bridge** — a Home Assistant app (add-on) that opens a real Chromium on the official login page, signs in with your credentials, reads the data and **signs out**.
2. **MyAcque** — the integration, which asks the app for the data and creates the entities.

## Requirements

- Home Assistant OS or Supervised (apps are needed), **amd64** only.
- About half a gigabyte of free RAM while a refresh runs (a few seconds to a minute, every few hours).

## Installation

### 1. The app (MyAcque Browser Bridge)

1. **Settings → Apps → App store** → ⋮ → **Repositories**, add `https://github.com/stefanodr/myacque-home-assistant`.
2. Install **MyAcque Browser Bridge**.
3. In its **Configuration**, set `api_token` to a long random string, then **Start** it (enable *Start on boot*).

### 2. The integration

**With HACS (recommended):**

1. Open **HACS** and search for **MyAcque**.
2. Click **Download**, then restart Home Assistant.

**Custom repository (alternative):** in **HACS** ⋮ → **Custom repositories**, add `https://github.com/stefanodr/myacque-home-assistant` with type **Integration**, download **MyAcque** and restart.

**Manual:** copy `custom_components/myacque` into your `custom_components` folder and restart.

### 3. Add it

**Settings → Devices & services → Add integration → MyAcque**, and enter:

- the e-mail and password you use on my.acque.net;
- the bridge address (default `http://f82ae9ee-myacque-browser:8099`). The `f82ae9ee` part comes from the repository address, so it is the same for everyone who installs the app from this repository; if the connection fails, open the app's **Info** page, read its **host name** and use `http://<host name>:8099`;
- the `api_token` you set in the app.

The first check performs a real login and can take up to a minute or two. Setup then logs in once more to load the data.

**Changed or reinstalled the app?** Use ⋮ → **Reconfigure** on the integration to change the bridge address and token without removing it.

**Options** (⚙ on the integration): update interval, 1–24 hours (default 6). Invoices and readings change rarely; every refresh is a real login on the portal, so do not poll often.

## What you get (per contract)

| Entity | Description |
| --- | --- |
| Outstanding balance | Amount currently due (EUR) |
| Overdue balance | Part of the balance already past its due date (EUR) |
| Last invoice | Amount of the latest invoice; attributes: number, type, status, issue and due date, residual |
| Last invoice due date | Due date of the latest invoice |
| Last invoice status | Status text shown by the portal (e.g. "Pagata") |
| Meter reading | Latest reading in m³ (actual or estimated), `total_increasing`, usable in the Energy dashboard; attributes: date, type, meter serial |
| Last actual reading | Latest reading taken by an operator or self-reading |
| Last reading date | Date of the latest reading |
| Contract status | Diagnostic: status, contract number, category, tariff |
| Unpaid invoices | Problem binary sensor: on if anything is left to pay; lists the unpaid invoices |

## Invoice PDFs and the new-invoice event

With the app **0.3.0 or newer**, the PDF of each new invoice (the "sintetica" summary bill) is downloaded by the app, saved by the integration in your **media folder** (`myacque/<contract>/<invoice number>.pdf`) and linked from the *Last invoice* sensor:

- `pdf_url` — a link that opens the PDF in the browser (valid for a limited time and renewed at every update);
- `pdf_file` — the path of the file on the Home Assistant host.

Example for a dashboard (Markdown card): `[Open the invoice]({{ state_attr('sensor.casa_last_invoice', 'pdf_url') }})`. Use your own entity name.

The files are served by the integration and need your Home Assistant login or that signed link, so they are never public. The Home Assistant **media browser does not list them**: it only shows audio, video and images. Look in the folder itself (File editor, Samba, SSH).

Only the newest invoices without a saved PDF are downloaded (up to three per contract and refresh), and a failed download never affects the other data. They are **not** put in `/config/www`. They contain personal data: delete them from the media folder whenever you like.

Whenever a new invoice appears, the event `myacque_new_invoice` is fired (not at startup, so old invoices are not announced). Example automation:

```yaml
triggers:
  - trigger: event
    event_type: myacque_new_invoice
actions:
  - action: notify.notify
    data:
      title: "New water bill"
      message: "{{ trigger.event.data.amount }} EUR, due {{ trigger.event.data.due_date }}"
```

Event data: `contract`, `contract_pk`, `invoice_number`, `amount`, `status`, `issue_date`, `due_date` and, when the PDF was saved, `pdf_file` and `pdf_url`.

## Dashboard cards

The integration ships two cards, available right after the update (no resource to add; if you do not see them, reload the page with Ctrl+F5):

```yaml
type: custom:myacque-billing-card   # Water bill: balance, last invoice, due date and PDF
title: Water bill                   # optional
```

```yaml
type: custom:myacque-readings-card  # Water readings: latest reading, chart and differences
title: Water readings               # optional
months: 12                          # months shown in the chart (0 = all)
rows: 6                             # history rows
```

Common options (all optional): `entry` (config entry ID, if you have more than one) and `contract` (contract number, to show only one). The *Bill* card also has `show_unpaid: false` to hide the list of other unpaid invoices. They also appear in the card picker ("MyAcque").

The **Open PDF** button uses the same signed link as `pdf_url`. The *Readings* card shows the supplier's readings and self-readings, not monthly consumption.

## Blueprint: phone notifications

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fstefanodr%2Fmyacque-home-assistant%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fmyacque%2Finvoice_alerts.yaml)

The blueprint `blueprints/automation/myacque/invoice_alerts.yaml` creates an automation with three push alerts (Home Assistant 2024.10 or newer). Import it with the button above, then **Settings → Automations → Create → Use a blueprint**.

1. **New invoice** — amount and due date; tapping the notification opens the PDF (`pdf_url`).
2. **Due date reminder** — only while something is unpaid; by default the day before at 09:00, with days and time of your choice (0 = the due day).
3. **Self-reading reminder** (off by default) — on the day of the month you choose (0 = the last day of the month), only if the last actual reading is older than the number of days you set; tapping opens the portal's self-reading page.

Limits:
- **The PDF cannot be attached** to a notification: iOS and Android do not allow PDF attachments. It opens when you tap, and what happens next depends on the app (on Android the PDF may be downloaded instead of shown).
- The integration **does not read the portal's self-reading window**: you pick the day, from your bill or the portal's self-reading page.
- The blueprint **never submits** readings or payments: it only notifies.

## Reading history

The *Meter reading* sensor has a `history` attribute with the readings of the last year (date, value, type `actual` or `estimated`), newest first. They are self-readings and occasional readings by the supplier, not monthly consumption.

## CAPTCHA

The portal's login uses an invisible reCAPTCHA v3, which scores how much a visitor looks like a person. The bridge does **not** try to solve or fake anything: it uses a real browser, on the official page, and the site's own script produces the token. It does not install stealth plugins or imitate human behaviour.

That means success is not guaranteed. If the portal or Google rejects the login, the integration says so (*"The portal asked for a CAPTCHA…"* or *"The portal login did not complete…"*) and nothing more can be done from here. Please open an issue with the relevant lines of the app log (without credentials).

A rejected password stops updates immediately and starts the re-authentication flow. Repeated logins that fail without a clear reason (three in a row) do the same, so a wrong password cannot keep hitting the portal.

## Privacy and security

- Your portal password is stored in the Home Assistant config entry, like for any integration that signs in to a cloud service, and is sent to the app over the internal Home Assistant network (plain HTTP, never leaves the host). The app's port is **not** exposed on your LAN by default.
- The app returns only the fields the integration needs: no name, address or tax code.
- Diagnostics downloads redact e-mail, password, bridge address/token and contract identifiers.
- The integration never calls payment, self-reading or contract-change endpoints.

## Troubleshooting

Check the **app log** first (Settings → Apps → MyAcque Browser Bridge → Log). For the integration enable debug logging and open an issue with the relevant lines (remove personal data):

```yaml
logger:
  logs:
    custom_components.myacque: debug
```

## Development

```bash
pip install -r requirements_test.txt
pytest
```

The tests use a fake bridge and a fake browser with synthetic data; no real account is needed.

## License

MIT
