/*
 * MyAcque dashboard cards (served by the integration, no resource to add):
 *   - custom:myacque-billing-card   "Bolletta acqua in corso"
 *   - custom:myacque-readings-card  "Letture acqua"
 * Plain web components: no external library. Data comes from the WebSocket
 * command `myacque/summary`. Every text coming from the portal is inserted as
 * text, never as HTML.
 */
(() => {
  const REFRESH_MS = 5 * 60 * 1000;
  const SVG = "http://www.w3.org/2000/svg";

  const TEXTS = {
    it: {
      billing_title: "Bolletta acqua",
      readings_title: "Letture acqua",
      to_pay: "Saldo da pagare",
      overdue: "Di cui scaduto",
      all_paid: "Tutto pagato",
      to_pay_chip: "Da pagare",
      overdue_chip: "Scaduto",
      last_invoice: "Ultima fattura",
      number: "Numero",
      amount: "Importo",
      status: "Stato",
      issued: "Emessa il",
      due: "Scadenza",
      due_today: "scade oggi",
      due_in: (n) => (n === 1 ? "scade domani" : `scade tra ${n} giorni`),
      due_ago: (n) => (n === 1 ? "scaduta da 1 giorno" : `scaduta da ${n} giorni`),
      open_pdf: "Apri PDF",
      unpaid: "Fatture da pagare",
      residual: "da pagare",
      none: "Nessun dato",
      loading: "Caricamento…",
      error: "Dati non disponibili. Controlla l'integrazione MyAcque.",
      meter: "Contatore",
      latest: "Ultima lettura",
      actual: "Lettura reale",
      estimated: "Stima",
      history: "Storico letture",
      difference: "Differenza",
      days: (n) => (n === 1 ? "1 giorno" : `${n} giorni`),
      note: "Letture del fornitore e autoletture: non sono consumi mensili.",
    },
    en: {
      billing_title: "Water bill",
      readings_title: "Water readings",
      to_pay: "Balance to pay",
      overdue: "Of which overdue",
      all_paid: "All paid",
      to_pay_chip: "To pay",
      overdue_chip: "Overdue",
      last_invoice: "Last invoice",
      number: "Number",
      amount: "Amount",
      status: "Status",
      issued: "Issued",
      due: "Due",
      due_today: "due today",
      due_in: (n) => (n === 1 ? "due tomorrow" : `due in ${n} days`),
      due_ago: (n) => (n === 1 ? "overdue by 1 day" : `overdue by ${n} days`),
      open_pdf: "Open PDF",
      unpaid: "Unpaid invoices",
      residual: "to pay",
      none: "No data",
      loading: "Loading…",
      error: "Data not available. Check the MyAcque integration.",
      meter: "Meter",
      latest: "Latest reading",
      actual: "Actual reading",
      estimated: "Estimate",
      history: "Reading history",
      difference: "Difference",
      days: (n) => (n === 1 ? "1 day" : `${n} days`),
      note: "Supplier readings and self-readings: not monthly consumption.",
    },
  };

  const STYLE = `
    :host { display: block; }
    ha-card { padding: 16px; }
    .title { font-size: 1.15em; font-weight: 500; margin: 0 0 12px; color: var(--primary-text-color); }
    .sub { color: var(--secondary-text-color); font-size: 0.85em; }
    .contract + .contract { margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--divider-color); }
    .head { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
    .big { font-size: 2em; font-weight: 500; line-height: 1.1; color: var(--primary-text-color); }
    .chip { display: inline-block; padding: 3px 10px; border-radius: 12px; font-size: 0.8em; font-weight: 500;
            color: #fff; background: var(--secondary-text-color); white-space: nowrap; }
    .chip.ok { background: var(--success-color, #43a047); }
    .chip.warn { background: var(--warning-color, #ffa000); }
    .chip.bad { background: var(--error-color, #db4437); }
    .section { margin-top: 14px; }
    .section h4 { margin: 0 0 6px; font-size: 0.8em; font-weight: 500; letter-spacing: .04em;
                  text-transform: uppercase; color: var(--secondary-text-color); }
    .row { display: flex; justify-content: space-between; gap: 12px; padding: 4px 0; }
    .row .k { color: var(--secondary-text-color); }
    .row .v { color: var(--primary-text-color); text-align: right; }
    .bad-text { color: var(--error-color, #db4437); }
    a.button { display: inline-block; margin-top: 10px; padding: 7px 14px; border-radius: 8px; text-decoration: none;
               background: var(--primary-color); color: var(--text-primary-color, #fff); font-weight: 500; }
    .msg { padding: 8px 0; color: var(--secondary-text-color); }
    svg { width: 100%; height: auto; display: block; }
    svg text { fill: var(--secondary-text-color); font-size: 9px; }
    table { width: 100%; border-collapse: collapse; }
    td { padding: 4px 0; }
    td.n { text-align: right; }
    .foot { margin-top: 12px; font-size: 0.75em; color: var(--secondary-text-color); }
  `;

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "class") node.className = value;
      else node.setAttribute(key, value === true ? "" : String(value));
    }
    for (const child of children.flat()) {
      if (child === undefined || child === null || child === false) continue;
      node.append(child.nodeType ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function svg(tag, attrs, ...children) {
    const node = document.createElementNS(SVG, tag);
    for (const [key, value] of Object.entries(attrs || {})) node.setAttribute(key, String(value));
    for (const child of children.flat()) {
      if (child) node.append(child.nodeType ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  // "YYYY-MM-DD" as a local date (no time-zone shift).
  function parseDay(text) {
    if (!text) return null;
    const [y, m, d] = String(text).split("-").map(Number);
    return y && m && d ? new Date(y, m - 1, d) : null;
  }

  function daysBetween(from, to) {
    return Math.round((to - from) / 86400000);
  }

  class MyacqueBase extends HTMLElement {
    constructor() {
      super();
      this._config = {};
      this._data = null;
      this._error = false;
      this._loadedAt = 0;
      this._loading = false;
      this.attachShadow({ mode: "open" });
    }

    setConfig(config) {
      this._config = { ...config };
      this._render();
    }

    set hass(hass) {
      this._hass = hass;
      const stale = Date.now() - this._loadedAt > REFRESH_MS;
      if (!this._loading && (this._data === null || stale) && !(this._error && !stale)) this._load();
    }

    connectedCallback() {
      this._render();
    }

    getCardSize() {
      return 4;
    }

    get _t() {
      const language = (this._hass?.locale?.language || this._hass?.language || "en").toLowerCase();
      return language.startsWith("it") ? TEXTS.it : TEXTS.en;
    }

    get _locale() {
      return this._hass?.locale?.language || this._hass?.language || "en";
    }

    _money(value) {
      return new Intl.NumberFormat(this._locale, { style: "currency", currency: "EUR" }).format(value ?? 0);
    }

    _number(value, digits = 2) {
      return new Intl.NumberFormat(this._locale, { maximumFractionDigits: digits }).format(value ?? 0);
    }

    _date(text, options = { day: "2-digit", month: "2-digit", year: "numeric" }) {
      const day = parseDay(text);
      return day ? new Intl.DateTimeFormat(this._locale, options).format(day) : "-";
    }

    async _load() {
      if (!this._hass) return;
      this._loading = true;
      try {
        const msg = { type: "myacque/summary" };
        if (this._config.entry) msg.entry_id = this._config.entry;
        this._data = await this._hass.callWS(msg);
        this._error = false;
      } catch (err) {
        this._error = true;
        this._data = null;
      } finally {
        this._loadedAt = Date.now();
        this._loading = false;
        this._render();
      }
    }

    _contracts() {
      const all = this._data?.contracts || [];
      const wanted = this._config.contract ? String(this._config.contract) : null;
      return wanted ? all.filter((c) => c.contract_pk === wanted) : all;
    }

    _render() {
      const root = this.shadowRoot;
      const card = el("ha-card", {});
      const t = this._t;
      const title = this._config.title ?? this._defaultTitle(t);
      if (title) card.append(el("div", { class: "title" }, title));
      if (this._error) card.append(el("div", { class: "msg" }, t.error));
      else if (this._data === null) card.append(el("div", { class: "msg" }, t.loading));
      else {
        const contracts = this._contracts();
        if (!contracts.length) card.append(el("div", { class: "msg" }, t.none));
        for (const contract of contracts) card.append(this._contract(contract));
      }
      root.replaceChildren(el("style", {}, STYLE), card);
    }
  }

  // ------------------------------------------------------------------ billing
  class MyacqueBillingCard extends MyacqueBase {
    _defaultTitle(t) {
      return t.billing_title;
    }

    static getStubConfig() {
      return {};
    }

    _dueText(invoice) {
      const t = this._t;
      const due = parseDay(invoice.due_date);
      if (!due || invoice.residual <= 0) return null;
      const now = new Date();
      const days = daysBetween(new Date(now.getFullYear(), now.getMonth(), now.getDate()), due);
      if (days > 0) return t.due_in(days);
      if (days === 0) return t.due_today;
      return t.due_ago(-days);
    }

    _contract(contract) {
      const t = this._t;
      const balance = contract.balance;
      const owed = balance ? balance.balance : 0;
      const overdue = balance ? balance.overdue : 0;
      let chip = el("span", { class: "chip ok" }, t.all_paid);
      if (overdue > 0) chip = el("span", { class: "chip bad" }, t.overdue_chip);
      else if (owed > 0) chip = el("span", { class: "chip warn" }, t.to_pay_chip);

      const box = el("div", { class: "contract" });
      box.append(
        el(
          "div",
          { class: "head" },
          el("div", {}, el("div", { class: "sub" }, t.to_pay), el("div", { class: "big" }, this._money(owed))),
          chip,
        ),
      );
      if (overdue > 0) {
        box.append(
          el("div", { class: "row" }, el("span", { class: "k" }, t.overdue), el("span", { class: "v bad-text" }, this._money(overdue))),
        );
      }

      const last = contract.last_invoice;
      if (last) {
        const dueText = this._dueText(last);
        const section = el("div", { class: "section" }, el("h4", {}, t.last_invoice));
        const rows = [
          [t.number, last.number],
          [t.amount, this._money(last.total)],
          [t.status, last.status || "-"],
          [t.issued, this._date(last.issue_date)],
          [t.due, dueText ? `${this._date(last.due_date)} (${dueText})` : this._date(last.due_date)],
        ];
        for (const [key, value] of rows) {
          section.append(el("div", { class: "row" }, el("span", { class: "k" }, key), el("span", { class: "v" }, value)));
        }
        if (last.pdf_url) section.append(el("a", { class: "button", href: last.pdf_url, target: "_blank", rel: "noopener" }, t.open_pdf));
        box.append(section);
      }

      const others = (contract.unpaid_invoices || []).filter((i) => !last || i.number !== last.number);
      if (this._config.show_unpaid !== false && others.length) {
        const section = el("div", { class: "section" }, el("h4", {}, t.unpaid));
        for (const invoice of others.slice(0, 5)) {
          section.append(
            el(
              "div",
              { class: "row" },
              el("span", { class: "k" }, `${invoice.number} · ${this._date(invoice.due_date)}`),
              el("span", { class: "v" }, `${this._money(invoice.residual)} ${t.residual}`),
              invoice.pdf_url ? el("a", { href: invoice.pdf_url, target: "_blank", rel: "noopener" }, "PDF") : null,
            ),
          );
        }
        box.append(section);
      }
      return box;
    }
  }

  // ----------------------------------------------------------------- readings
  class MyacqueReadingsCard extends MyacqueBase {
    _defaultTitle(t) {
      return t.readings_title;
    }

    static getStubConfig() {
      return { months: 12, rows: 6 };
    }

    _chart(items) {
      // items: oldest first
      const width = 320;
      const height = 120;
      const pad = { l: 34, r: 8, t: 8, b: 20 };
      const times = items.map((i) => parseDay(i.date).getTime());
      const values = items.map((i) => i.value);
      const tMin = Math.min(...times);
      const tMax = Math.max(...times);
      let vMin = Math.min(...values);
      let vMax = Math.max(...values);
      if (vMin === vMax) {
        vMin -= 1;
        vMax += 1;
      }
      const x = (time) => pad.l + (tMax === tMin ? (width - pad.l - pad.r) / 2 : ((time - tMin) / (tMax - tMin)) * (width - pad.l - pad.r));
      const y = (value) => pad.t + (1 - (value - vMin) / (vMax - vMin)) * (height - pad.t - pad.b);

      const chart = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
      for (const value of [vMin, vMax]) {
        chart.append(svg("line", { x1: pad.l, x2: width - pad.r, y1: y(value), y2: y(value), stroke: "var(--divider-color)", "stroke-width": 1 }));
        chart.append(svg("text", { x: pad.l - 4, y: y(value) + 3, "text-anchor": "end" }, this._number(value, 0)));
      }
      const points = items.map((i, n) => `${x(times[n])},${y(i.value)}`).join(" ");
      chart.append(svg("polyline", { points, fill: "none", stroke: "var(--primary-color)", "stroke-width": 2, "stroke-linejoin": "round" }));
      items.forEach((item, n) => {
        const actual = item.type === "actual";
        chart.append(
          svg("circle", {
            cx: x(times[n]),
            cy: y(item.value),
            r: 3.5,
            fill: actual ? "var(--primary-color)" : "var(--card-background-color, #fff)",
            stroke: "var(--primary-color)",
            "stroke-width": 1.5,
          }),
        );
      });
      const short = { month: "short", year: "2-digit" };
      chart.append(svg("text", { x: pad.l, y: height - 4, "text-anchor": "start" }, this._date(items[0].date, short)));
      chart.append(svg("text", { x: width - pad.r, y: height - 4, "text-anchor": "end" }, this._date(items.at(-1).date, short)));
      return chart;
    }

    _contract(contract) {
      const t = this._t;
      const all = contract.readings || [];
      const box = el("div", { class: "contract" });
      if (!all.length) {
        box.append(el("div", { class: "msg" }, t.none));
        return box;
      }
      const latest = all[0];
      const unit = latest.unit || "m³";
      const typeLabel = (item) => (item.type === "actual" ? t.actual : t.estimated);
      box.append(
        el(
          "div",
          { class: "head" },
          el(
            "div",
            {},
            el("div", { class: "sub" }, t.latest),
            el("div", { class: "big" }, `${this._number(latest.value)} ${unit}`),
            el("div", { class: "sub" }, this._date(latest.date)),
          ),
          el("span", { class: latest.type === "actual" ? "chip ok" : "chip" }, typeLabel(latest)),
        ),
      );
      if (contract.meter_serial) {
        box.append(el("div", { class: "sub" }, `${t.meter} ${contract.meter_serial}`));
      }

      const months = this._config.months ?? 12;
      let visible = all;
      if (months > 0) {
        const limit = new Date();
        limit.setMonth(limit.getMonth() - months);
        visible = all.filter((r) => parseDay(r.date) >= limit);
        if (visible.length < 2) visible = all.slice(0, 2);
      }
      if (visible.length >= 2) box.append(el("div", { class: "section" }, this._chart([...visible].reverse())));

      const rows = this._config.rows ?? 6;
      const section = el("div", { class: "section" }, el("h4", {}, t.history));
      const table = el("table", {});
      all.slice(0, rows).forEach((item, n) => {
        const older = all[n + 1];
        let diff = "";
        if (older) {
          const delta = item.value - older.value;
          const days = daysBetween(parseDay(older.date), parseDay(item.date));
          diff = `${delta >= 0 ? "+" : ""}${this._number(delta)} ${unit} · ${t.days(days)}`;
        }
        table.append(
          el(
            "tr",
            {},
            el("td", {}, this._date(item.date)),
            el("td", { class: "sub" }, typeLabel(item)),
            el("td", { class: "n" }, `${this._number(item.value)} ${unit}`),
            el("td", { class: "n sub" }, diff),
          ),
        );
      });
      section.append(table);
      box.append(section);
      box.append(el("div", { class: "foot" }, t.note));
      return box;
    }
  }

  customElements.define("myacque-billing-card", MyacqueBillingCard);
  customElements.define("myacque-readings-card", MyacqueReadingsCard);
  window.customCards = window.customCards || [];
  window.customCards.push(
    {
      type: "myacque-billing-card",
      name: "MyAcque - Bolletta acqua",
      description: "Saldo da pagare, ultima fattura e PDF / Balance, last invoice and PDF",
    },
    {
      type: "myacque-readings-card",
      name: "MyAcque - Letture acqua",
      description: "Storico delle letture del contatore / Meter reading history",
    },
  );
})();
