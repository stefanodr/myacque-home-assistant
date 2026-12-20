import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { JSDOM } from "jsdom";

const SOURCE = readFileSync(new URL("../../custom_components/myacque/frontend/myacque-cards.js", import.meta.url), "utf8");

function iso(offsetDays) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const invoice = (over = {}) => ({
  number: "N1", total: 68.42, residual: 0, status: "Pagata", type: "Fattura",
  issue_date: iso(-20), due_date: iso(8), pdf_url: "/api/myacque/invoice/1/N1?authSig=x", ...over,
});
const contract = (over = {}) => ({
  contract_pk: "1", title: "Casa", utility: "Acqua", status: "Attivo", meter_serial: "0000123",
  balance: { balance: 0, overdue: 0, not_overdue: 0 },
  last_invoice: invoice(), unpaid_invoices: [],
  readings: [
    { date: iso(-30), value: 369, type: "estimated", unit: "m³" },
    { date: iso(-60), value: 355, type: "actual", unit: "m³" },
    { date: iso(-200), value: 300, type: "actual", unit: "m³" },
  ],
  ...over,
});

async function mount(tag, config, summary, language = "it") {
  const dom = new JSDOM("<!doctype html><body></body>", { runScripts: "outside-only" });
  dom.window.eval(SOURCE);
  const card = dom.window.document.createElement(tag);
  dom.window.document.body.append(card);
  card.setConfig(config);
  const calls = [];
  card.hass = {
    locale: { language },
    callWS: async (msg) => {
      calls.push(msg);
      if (summary instanceof Error) throw summary;
      return summary;
    },
  };
  await new Promise((resolve) => setTimeout(resolve, 0));
  return { card, root: card.shadowRoot, text: card.shadowRoot.textContent, calls, window: dom.window };
}

const data = (contracts) => ({ entry_id: "e1", title: "MyAcque", contracts });

test("both cards are registered and listed for the card picker", async () => {
  const { window } = await mount("myacque-billing-card", {}, data([contract()]));
  assert.ok(window.customElements.get("myacque-billing-card"));
  assert.ok(window.customElements.get("myacque-readings-card"));
  assert.deepEqual([...window.customCards].map((c) => c.type), ["myacque-billing-card", "myacque-readings-card"]);
});

test("billing card: all paid, last invoice and PDF link", async () => {
  const { root, text, calls } = await mount("myacque-billing-card", {}, data([contract()]));
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [{ type: "myacque/summary" }]);
  assert.match(text, /Bolletta acqua/);
  assert.match(text, /Tutto pagato/);
  assert.match(text, /68,42/);
  assert.match(text, /Pagata/);
  const link = root.querySelector("a.button");
  assert.equal(link.getAttribute("href"), "/api/myacque/invoice/1/N1?authSig=x");
  assert.equal(link.getAttribute("rel"), "noopener");
});

test("billing card: amount to pay and days left", async () => {
  const unpaid = invoice({ residual: 40, status: "Da pagare", due_date: iso(1) });
  const c = contract({ balance: { balance: 40, overdue: 0, not_overdue: 40 }, last_invoice: unpaid, unpaid_invoices: [unpaid] });
  const { root, text } = await mount("myacque-billing-card", {}, data([c]));
  assert.ok(root.querySelector(".chip.warn"));
  assert.match(text, /Da pagare/);
  assert.match(text, /scade domani/);
});

test("billing card: overdue invoices are flagged", async () => {
  const old = invoice({ number: "N0", residual: 10, due_date: iso(-3), pdf_url: null });
  const c = contract({ balance: { balance: 10, overdue: 10, not_overdue: 0 }, last_invoice: old, unpaid_invoices: [old] });
  const { root, text } = await mount("myacque-billing-card", {}, data([c]));
  assert.ok(root.querySelector(".chip.bad"));
  assert.match(text, /scaduta da 3 giorni/);
  assert.equal(root.querySelector("a.button"), null); // no PDF, no button
});

test("billing card: other unpaid invoices are listed", async () => {
  const last = invoice({ number: "N2" });
  const older = invoice({ number: "N1", residual: 20, due_date: iso(-40) });
  const c = contract({ last_invoice: last, unpaid_invoices: [older] });
  const { text } = await mount("myacque-billing-card", {}, data([c]));
  assert.match(text, /Fatture da pagare/);
  assert.match(text, /N1/);
});

test("billing card: English, custom title, contract filter", async () => {
  const other = contract({ contract_pk: "2", title: "Other" });
  const { text } = await mount("myacque-billing-card", { title: "My bill", contract: "1" }, data([contract(), other]), "en");
  assert.match(text, /My bill/);
  assert.match(text, /Balance to pay/);
  assert.match(text, /All paid/);
  assert.match(text, /Open PDF/);
});

test("data coming from the portal is text, never HTML", async () => {
  const evil = invoice({ status: '<img src=x onerror="window.pwned=1">', number: "<b>1</b>" });
  const { root, window } = await mount("myacque-billing-card", {}, data([contract({ last_invoice: evil })]));
  assert.equal(root.querySelector("img"), null);
  assert.equal(root.querySelector("b"), null);
  assert.equal(window.pwned, undefined);
  assert.match(root.textContent, /<img src=x/);
});

test("entry id is passed to the WebSocket command", async () => {
  const { calls } = await mount("myacque-billing-card", { entry: "abc" }, data([contract()]));
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [{ type: "myacque/summary", entry_id: "abc" }]);
});

test("error and empty states", async () => {
  let r = await mount("myacque-billing-card", {}, new Error("not_found"));
  assert.match(r.text, /Dati non disponibili/);
  r = await mount("myacque-readings-card", {}, data([]));
  assert.match(r.text, /Nessun dato/);
});

test("readings card: latest value, chart and differences", async () => {
  const { root, text } = await mount("myacque-readings-card", { months: 3 }, data([contract()]));
  assert.match(text, /Letture acqua/);
  assert.match(text, /369/);
  assert.match(text, /Stima/);
  assert.match(text, /0000123/);
  assert.match(text, /\+14 m³ · 30 giorni/); // 369 - 355 over 30 days
  assert.match(text, /non sono consumi mensili/);
  assert.equal(root.querySelectorAll("svg circle").length, 2); // 3 months window: the 200-day-old one is out
  assert.ok(root.querySelector("svg polyline"));
  const filled = [...root.querySelectorAll("svg circle")].map((c) => c.getAttribute("fill"));
  assert.equal(new Set(filled).size, 2); // actual and estimated look different
});

test("readings card: months=0 shows everything, rows limits the table", async () => {
  const { root, text } = await mount("myacque-readings-card", { months: 0, rows: 2 }, data([contract()]));
  assert.equal(root.querySelectorAll("svg circle").length, 3);
  assert.equal(root.querySelectorAll("table tr").length, 2);
  assert.doesNotMatch(text, /300 m³/);
});

test("readings card: a single reading draws no chart and does not crash", async () => {
  const c = contract({ readings: [{ date: iso(-5), value: 10, type: "actual", unit: "m³" }] });
  const { root, text } = await mount("myacque-readings-card", {}, data([c]));
  assert.equal(root.querySelector("svg"), null);
  assert.match(text, /Lettura reale/);
});
