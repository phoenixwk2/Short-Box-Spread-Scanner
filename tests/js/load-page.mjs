// Loads the real inline script of index.html into a Node `vm` context with a permissive fake DOM, so the page's own
// functions (rate maths, flags, row building, CSV, backend mapping, auto-refresh back-off) are tested, not copies of them.
// No packages: only Node's built-in modules. Nothing here touches the network.
import { readFileSync } from "node:fs";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
export const PAGE_HTML = readFileSync(join(HERE, "..", "..", "index.html"), "utf8");
export const FIXED_NOW = Date.UTC(2027, 0, 4, 15, 0, 0);          // Mon 4 Jan 2027, 10:00 New York

function stub() {            // an element that accepts any property read, write or call
  const store = {};
  const fn = function () {};
  return new Proxy(fn, {
    get(_t, k) {
      if (k === Symbol.toPrimitive) return () => "";
      if (k === "then") return undefined;
      if (k === "length") return 0;
      if (k === "dataset") return (store.dataset ||= {});
      if (!(k in store)) store[k] = k === "classList" || k === "style" ? stub() : stub();
      return store[k];
    },
    set(_t, k, v) { store[k] = v; return true; },
    apply() { return stub(); },
  });
}

export function loadPage({ served = false, origin = "http://127.0.0.1:8780", storage = {}, fetchImpl } = {}) {
  const elements = new Map();
  const el = (sel) => { if (!elements.has(sel)) elements.set(sel, stub()); return elements.get(sel); };
  class FakeDate extends Date {
    constructor(...a) { a.length ? super(...a) : super(FIXED_NOW); }
    static now() { return FIXED_NOW; }
  }
  const fetchCalls = [];
  const intervals = new Map();          // the page's timers, run by hand with tick()
  let nextTimer = 1;
  const ctx = {
    console, URL, URLSearchParams, Blob, AbortController, Intl, Math, JSON, Number, String, Array, Object, Set, Map,
    Promise, Error, TypeError, RegExp, Date: FakeDate, isFinite, parseFloat, parseInt,
    setTimeout: () => 0, clearTimeout: () => {}, setInterval: (fn, ms) => { const id = nextTimer++; intervals.set(id, { fn, ms }); return id; }, clearInterval: (id) => { intervals.delete(id); },
    document: {
      querySelector: (s) => (s === 'meta[name="sbs-served-by-backend"]' ? (served ? stub() : null) : el(s)),
      querySelectorAll: () => [], getElementById: (id) => el("#" + id), createElement: () => stub(), body: stub(),
      addEventListener() {}, hidden: false,
    },
    localStorage: { getItem: (k) => (k in storage ? storage[k] : null), setItem: (k, v) => { storage[k] = String(v); }, removeItem() {} },
    navigator: {}, location: { origin, protocol: "http:", hostname: new URL(origin).hostname },
    fetch: (...a) => { fetchCalls.push(a); return fetchImpl ? fetchImpl(...a) : Promise.reject(new TypeError("no network in tests")); },
  };
  ctx.window = ctx; ctx.globalThis = ctx;
  vm.createContext(ctx);
  const m = PAGE_HTML.match(/<script>([\s\S]*?)<\/script>/);
  if (!m) throw new Error("no inline script found in index.html");
  // Appended inside the same script so it can see the page's top-level let/const bindings.
  const probe = `
;globalThis.__page = {
  get prefs() { return prefs; }, get snap() { return snap; }, set snap(v) { snap = v; },
  get pausedUntil() { return pausedUntil; }, set pausedUntil(v) { pausedUntil = v; },
  get autoFails() { return autoFails; }, set autoFails(v) { autoFails = v; },
  set fromAuto(v) { fromAuto = v; }, get lastBudget() { return lastBudget; }, get allRows() { return allRows; },
  get bm() { return bm; }, set bm(v) { bm = v; },
  get SERVED() { return SERVED; }, get DEFAULTS() { return DEFAULTS; },
  rate, tradeFlags, FLAG_RULES, backendToSnap, legArr, computeRows, render, rowsToCsv, csvCell, tosString, tosExpiry,
  localBase, refreshLocal, setupAuto, budgetNote, daysBetween, todayET, r2, parseNums, divisible, sofrCompare,
};`;
  vm.runInContext(m[1] + probe, ctx, { filename: "index.html<script>" });
  const tick = () => { for (const t of [...intervals.values()]) t.fn(); };
  return { page: ctx.__page, ctx, el, fetchCalls, storage, intervals, tick };
}

// A backend /api/snapshot body with one SPXW expiry and the given strikes (all numbers invented).
export function backendBody({ strikes = [7500, 7600], expiry = "2027-04-23", root = "SPXW", settle = "PM", dte = 109,
  call = {}, put = {}, spot = 7550, time = FIXED_NOW } = {}) {
  const q = (o) => Object.assign({ symbol: "X", bid: 10, ask: 10.2, bid_size: 10, ask_size: 10, volume: 100, open_interest: 1000, quote_time_ms: time }, o);
  // Invented bids chosen so the 7500/7600 box credits about 99.0 at mid (a plausible financing rate), asks are bid + 0.20.
  const callBid = { 7500: 100, 7600: 51 }, putBid = { 7500: 20, 7600: 70 };
  return {
    provider: "demo", spot, fetched_at_ms: FIXED_NOW, newest_quote_ms: time, warnings: [], requests: 3, limit_per_min: 60,
    chains: [{ root, settle, expiry, dte, strikes: strikes.map((k) => ({ strike: k,
      call: q(Object.assign({ bid: callBid[k] || 20, ask: (callBid[k] || 20) + 0.2 }, typeof call === "function" ? call(k) : call)),
      put: q(Object.assign({ bid: putBid[k] || 20, ask: (putBid[k] || 20) + 0.2 }, typeof put === "function" ? put(k) : put)) })) }],
  };
}
