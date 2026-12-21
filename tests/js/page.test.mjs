// Page tests: run with `node --test tests/js/page.test.mjs` (Node 20+, no packages).
import test from "node:test";
import assert from "node:assert/strict";
import { loadPage, backendBody, PAGE_HTML, FIXED_NOW } from "./load-page.mjs";

const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} is not within ${eps} of ${b}`);

test("the page loads with no network calls and starts on the claude source by default", () => {
  const { page, fetchCalls } = loadPage();
  assert.equal(fetchCalls.length, 0);
  assert.equal(page.prefs.source, "claude");
  assert.equal(page.SERVED, false);
});

test("served by the backend: starts on the local source with its own origin", () => {
  const { page } = loadPage({ served: true, origin: "http://127.0.0.1:8780" });
  assert.equal(page.prefs.source, "local");
  assert.equal(page.prefs.backendUrl, "http://127.0.0.1:8780");
});

test("saved settings win over the served defaults", () => {
  const { page } = loadPage({ served: true, storage: { shortBoxLivePrefs: JSON.stringify({ source: "claude" }) } });
  assert.equal(page.prefs.source, "claude");
});

test("rate maths: annual and simple, and refusals", () => {
  const { page } = loadPage();
  near(page.rate(100, 95, 365, "eff"), 100 / 95 - 1);
  near(page.rate(100, 95, 365, "simple"), 100 / 95 - 1);
  near(page.rate(100, 95, 182.5, "simple"), (100 / 95 - 1) * 2);
  near(page.rate(100, 95, 182.5, "eff"), Math.pow(100 / 95, 2) - 1);
  assert.equal(page.rate(100, 100, 100, "eff"), null);      // no interest
  assert.equal(page.rate(100, 101, 100, "eff"), null);      // credit above the width
  assert.equal(page.rate(100, 0, 100, "eff"), null);
  assert.equal(page.rate(100, 95, 0, "eff"), null);
});

test("backend address must be this machine", () => {
  const { page } = loadPage();
  const ok = (u) => { page.prefs.backendUrl = u; return page.localBase(); };
  assert.equal(ok("http://127.0.0.1:8780"), "http://127.0.0.1:8780");
  assert.equal(ok("http://localhost:9000/"), "http://localhost:9000");
  for (const bad of ["https://127.0.0.1:8780", "http://example.com", "http://127.0.0.1.evil.com", "http://localhost" + "@" + "evil.com", "http://127.0.0.1:80" + "@" + "evil.com",   // userinfo tricks, built at run time
    
    "http://evil.com#@127.0.0.1", "http://192.168.1.5:8780", "http://0.0.0.0:8780", "file:///etc/passwd", "not a url", ""]) {
    assert.throws(() => ok(bad), /(valid URL|must be http)/, bad);
  }
});

test("backend rows map to the page's snapshot; one-sided and crossed legs are dropped", () => {
  const { page } = loadPage();
  const body = backendBody({ strikes: [7500, 7600] });
  body.chains[0].strikes[0].call.bid = 0;                      // one-sided: no bid
  body.chains[0].strikes[1].put.ask = 5; body.chains[0].strikes[1].put.bid = 70;   // crossed
  assert.equal(page.backendToSnap(body, {}).datasets.length, 0, "both strikes should have been dropped");
  const good = page.backendToSnap(backendBody(), { chain: "SPXW" });
  const ds = good.datasets[0];
  assert.equal(ds.chain, "SPXW"); assert.equal(ds.settle, "PM"); assert.equal(ds.exp, "2027-04-23");
  assert.deepEqual(Object.keys(ds.strikes), ["7500", "7600"]);
  const call = ds.strikes[7500].c;
  assert.equal(call[0], 100); near(call[1], 100.2); assert.equal(call[2], 10);
  assert.equal(call[6], FIXED_NOW, "quote time carried at index 6");
  assert.equal(good.source, "Demo (synthetic data)");
  assert.equal(good.spot, 7550);
});

function rowsFor(over = {}, prefs = {}) {
  const { page, el } = loadPage();
  Object.assign(page.prefs, { source: "local", chain: "SPXW", dteMin: 90, dteMax: 130, range: 150, mult: 25, widths: "100",
    strikes: "", slip: 0, fee: 0, minSize: 1, tickOn: false, basis: "eff", sort: "rate", sofrBand: "", sofrOverride: "4.0",
    sofrAdj: false, bench: "" }, prefs);
  const bodyOpts = Object.assign({ strikes: [7500, 7600] }, over);
  page.snap = page.backendToSnap(backendBody(bodyOpts), { chain: "SPXW" });
  page.snap.spot = 7550;
  return { page, rows: page.computeRows(), el };
}

test("a box row: credit, natural credit, rate, days and the order string", () => {
  const { page, rows } = rowsFor();
  assert.equal(rows.length, 1);
  const r = rows[0];
  near(r.mc, 99.0);                                                // 100.1 - 51.1 + 70.1 - 20.1
  near(r.nat, 98.6);                                               // sell at bids, buy at asks: 100 - 51.2 + 70 - 20.2
  near(r.c, 99.0);                                                 // no slippage in this setup
  near(r.rt, Math.pow(100 / 99, 365 / 109) - 1);
  assert.equal(r.d, 109);                                          // 4 Jan 2027 to 23 Apr 2027
  assert.equal(r.size, 10);
  assert.equal(page.tosString(r), "SELL -1 IRON CONDOR SPX 100 (Weeklys) 23 APR 27 7500/7600/7600/7500 CALL/PUT @99.00 LMT");
});

test("slippage lowers the credit by that amount", () => {
  const r = rowsFor({}, { slip: 0.1 }).rows[0];
  near(r.c, 98.9); near(r.mc, 99.0);
});

test("costs per box lower the credit and so raise the rate; zero costs change nothing", () => {
  const base = rowsFor({}, { fee: 0 }).rows[0];
  const withFee = rowsFor({}, { fee: 10 }).rows[0];
  assert.equal(base.feeC, 0);
  near(withFee.feeC, 0.1);
  near(withFee.cEff, 98.9);
  near(withFee.c, 99.0, 1e-9);                                     // the order credit itself is unchanged
  near(withFee.rt, Math.pow(100 / 98.9, 365 / 109) - 1);
  assert.ok(withFee.rt > base.rt);
});

test("minimum leg size filters rows", () => {
  assert.equal(rowsFor({}, { minSize: 20 }).rows.length, 0);
  assert.equal(rowsFor({}, { minSize: 10 }).rows.length, 1);
});

test("SOFR band hides pairs whose rate is far from SOFR", () => {
  const near1 = rowsFor({}, { sofrOverride: "3.4", sofrBand: "1" }).rows.length;   // rate is about 3.4%
  const far = rowsFor({}, { sofrOverride: "6", sofrBand: "1" }).rows.length;
  assert.equal(near1, 1); assert.equal(far, 0);
});

test("trade flags: thresholds and boundaries", () => {
  const { page } = loadPage();
  const base = { W: 100, size: 10, rm: 0.04, rn: 0.05, rt: 0.05, legTimes: [1000, 1000, 1000, 1000], now: 1000 };
  const f = (o, s = 0.043) => page.tradeFlags(Object.assign({}, base, o), s).map((x) => x.k).join(",");
  assert.equal(f({}), "");
  assert.equal(f({ size: 4 }), "thin"); assert.equal(f({ size: 5 }), "");
  assert.equal(f({ rn: 0.06 }), "wide"); assert.equal(f({ rn: 0.0549 }), "");
  assert.equal(f({ now: 1000 + 16 * 60000 }), "stale"); assert.equal(f({ now: 1000 + 14 * 60000 }), "");
  assert.equal(f({ legTimes: [null, null, null, null], now: 5e7 }), "", "no quote times, no stale flag");
  assert.equal(f({ rt: 0.04 }), "cheap"); assert.equal(f({ rt: 0.04 }, null), "");
  assert.equal(f({ size: 1, rn: 0.07, now: 1e7 }), "thin,wide,stale");
  for (const flag of page.tradeFlags({ ...base, size: 1 }, null)) assert.ok(flag.d.length > 10, "every flag explains itself");
});

test("stale quotes in the data produce a Stale flag on the row", () => {
  const old = FIXED_NOW - 40 * 60000;
  const { rows } = rowsFor({ time: old });
  assert.deepEqual(rows[0].flags.map((x) => x.k).includes("stale"), true);
  const fresh = rowsFor({}).rows[0];
  assert.equal(fresh.flags.some((x) => x.k === "stale"), false);
});

test("CSV: cell escaping and formula guard", () => {
  const { page } = loadPage();
  const c = page.csvCell;
  assert.deepEqual([c("=1+1"), c("+x"), c("-5"), c("@x"), c("a,b"), c('say "hi"'), c(null), c(undefined), c(1.5), c(NaN)],
    ["'=1+1", "'+x", "'-5", "'@x", '"a,b"', '"say ""hi"""', "", "", "1.5", ""]);
});

test("CSV: header, one line per pair, source and time on every row", () => {
  const { page, rows } = rowsFor();
  const csv = page.rowsToCsv(rows);
  const lines = csv.split("\r\n").filter(Boolean);
  assert.equal(lines.length, 1 + rows.length);
  const head = lines[0].split(",");
  assert.deepEqual(head.slice(0, 3), ["source", "pulled_at", "rate_basis"]);
  assert.equal(lines[1].split(",").length >= head.length, true);
  assert.match(lines[1], /2027-01-04T15:00:00\.000Z/);
});

test("render writes the ranked list with flags into the page", () => {
  const { page, el } = rowsFor({ time: FIXED_NOW - 40 * 60000 });
  page.render();
  const html = el("#list").innerHTML;
  assert.match(html, /7500 \/ 7600/); assert.match(html, /class="flag">Stale</); assert.match(html, /ThinkorSwim order/);
  assert.equal(page.allRows.length, 1);
});

test("auto-refresh: a 429 pauses for Retry-After, and the status says so", async () => {
  const { page, ctx, el } = loadPage();
  page.prefs.source = "local";
  ctx.localGet = async () => { const e = new Error("Rate limit hit; paused."); e.status = 429; e.retryAfter = 7; throw e; };
  await page.refreshLocal();
  const wait = page.pausedUntil - FIXED_NOW;
  assert.ok(wait > 6000 && wait <= 7000 + 5, String(wait));
  assert.match(String(el("#status").textContent), /paused for 7 s/);
});

test("auto-refresh timer: runs on schedule, skips while paused or busy", async () => {
  const { page, ctx, intervals, tick } = loadPage();
  page.prefs.source = "local"; page.prefs.auto = "60";
  let calls = 0;
  ctx.localGet = async (path) => { if (path === "/api/snapshot") calls++; return path === "/api/snapshot" ? backendBody() : {}; };
  page.setupAuto();
  assert.equal(intervals.size, 1); assert.equal([...intervals.values()][0].ms, 60000);
  tick(); await new Promise((r) => setImmediate(r));
  assert.equal(calls, 1, "a tick refreshes");
  page.pausedUntil = FIXED_NOW + 30000;                 // rate-limited: Date.now() is fixed in tests
  tick(); await new Promise((r) => setImmediate(r));
  assert.equal(calls, 1, "a tick during the pause does nothing");
  page.pausedUntil = 0;
  tick(); await new Promise((r) => setImmediate(r));
  assert.equal(calls, 2, "after the pause it runs again");
  page.prefs.auto = "0"; page.setupAuto();
  assert.equal(intervals.size, 0, "turning auto-refresh off clears the timer");
});

test("auto-refresh turns itself off after 3 failed auto refreshes, but not after manual ones", async () => {
  const { page, ctx } = loadPage();
  page.prefs.source = "local"; page.prefs.auto = "60";
  ctx.localGet = async () => { throw new Error("boom"); };
  for (let i = 0; i < 3; i++) { page.fromAuto = true; await page.refreshLocal(); }
  assert.equal(page.prefs.auto, "0");
  page.prefs.auto = "60"; page.autoFails = 0;
  for (let i = 0; i < 5; i++) await page.refreshLocal();
  assert.equal(page.prefs.auto, "60");
});

test("a successful refresh resets the failure count and reports the budget", async () => {
  const { page, ctx, el } = loadPage();
  page.prefs.source = "local"; page.prefs.auto = "60"; page.autoFails = 2;
  ctx.localGet = async () => backendBody();
  await page.refreshLocal();
  assert.equal(page.autoFails, 0);
  assert.deepEqual({ ...page.lastBudget }, { used: 3, limit: 60 });
  assert.match(String(el("#status").textContent), /3 of 60 per minute/);
});

test("budget warning appears only when the interval would use most of the budget", async () => {
  const run = async (requests, auto) => {
    const { page, ctx } = loadPage();
    page.prefs.source = "local"; page.prefs.auto = auto;
    const body = backendBody(); body.requests = requests; body.limit_per_min = 60;
    ctx.localGet = async () => body;
    await page.refreshLocal();
    return page.budgetNote();
  };
  assert.doesNotMatch(await run(3, "60"), /most of the budget/);      // 3 per minute of 60
  assert.match(await run(50, "60"), /most of the budget/);            // 50 per minute of 60
  assert.doesNotMatch(await run(50, "300"), /most of the budget/);    // 10 per minute of 60 at 5-minute spacing
  assert.doesNotMatch(await run(50, "0"), /most of the budget/);      // auto-refresh off
  assert.match(await run(50, "0"), /50 of 60 per minute/);
});

test("index.html has no third-party URLs and no inline font links", () => {
  const urls = new Set(PAGE_HTML.match(/https?:\/\/[A-Za-z0-9.\-]+/g) || []);
  for (const u of urls) assert.ok(["http://127.0.0.1", "http://localhost", "http://"].includes(u), u);
  assert.ok(!/<link[^>]+stylesheet/i.test(PAGE_HTML));
});

test("the card says where its SOFR came from: override (even 0) or the loaded benchmark", () => {
  const { page, el } = loadPage();
  Object.assign(page.prefs, { source: "local", strikes: "", widths: "100", dteMin: 30, dteMax: 400, range: 500, sofrBand: "", sofrAdj: false });
  page.snap = page.backendToSnap(backendBody());
  page.bm = { rows: [{ id: "SOFR", label: "SOFR (overnight)", date: "2026-12-31", value: 4.3 }], fetchedAt: FIXED_NOW, source: "FRED" };
  const card = () => { page.render(); return String(el("#list").innerHTML); };
  page.prefs.sofrOverride = "";
  assert.match(card(), /SOFR used<\/span><strong>4\.30% \(FRED, Dec 31\)/);
  page.prefs.sofrOverride = "0";
  assert.match(card(), /SOFR used<\/span><strong>0\.00% \(your override\)/);
});

test("the SOFR override starts blank even if one was saved; other settings are kept", () => {
  const { page } = loadPage({ storage: { shortBoxLivePrefs: JSON.stringify({ sofrOverride: "0", sofrBand: "1" }) } });
  assert.equal(page.prefs.sofrOverride, "");
  assert.equal(page.prefs.sofrBand, "1");
});

test("Strikes within is raised to the largest width on refresh, except with specific strikes", async () => {
  const urls = [];
  const fetchImpl = async (u) => { urls.push(String(u)); return { ok: true, status: 200, json: async () => backendBody() }; };
  const { page, el } = loadPage({ served: true, fetchImpl });
  const scan = async (settings) => {
    Object.assign(page.prefs, settings);
    urls.length = 0;
    await page.refreshLocal();
    return { sent: new URL(urls.find((u) => u.includes("/api/snapshot"))).searchParams.get("range"), status: el("#status").textContent };
  };
  let r = await scan({ range: 25, widths: "50, 125", strikes: "" });
  assert.equal(r.sent, "125"); assert.equal(page.prefs.range, 125); assert.match(r.status, /raised from 25 to 125/);
  r = await scan({ range: 150, widths: "125", strikes: "" });
  assert.equal(r.sent, "150"); assert.doesNotMatch(r.status, /raised/);
  r = await scan({ range: 25, widths: "125", strikes: "7500, 7600" });
  assert.equal(r.sent, "25"); assert.equal(page.prefs.range, 25); assert.doesNotMatch(r.status, /raised/);
});
