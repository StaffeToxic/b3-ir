// Opens the built site in Chrome and checks: same answers as the installed b3-ir, no way out
// for data after the seal, and use without internet.
// usage: node browser/test.mjs SITE REFERENCE   (CHROME=path to the browser, if not found)
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync } from "node:fs";
import { createHash } from "node:crypto";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { isDeepStrictEqual } from "node:util";
import puppeteer from "puppeteer-core";

const [site, reference] = process.argv.slice(2);
const CHROME = [
  process.env.CHROME,
  "/usr/bin/google-chrome",
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
].find((file) => file && existsSync(file));
const TYPES = { ".html": "text/html; charset=utf-8", ".mjs": "text/javascript", ".js": "text/javascript", ".json": "application/json", ".wasm": "application/wasm", ".txt": "text/plain; charset=utf-8" };

let failures = 0;
function check(ok, name, detail = "") {
  if (!ok) failures += 1;
  console.log(ok ? "ok  " : "FAIL", name, ok ? "" : detail);
}
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Like GitHub Pages: a sub-path, GET only, no special headers.
async function serve(folder) {
  const files = new Map();
  for (const name of readdirSync(folder, { recursive: true })) {
    const file = path.join(folder, name);
    if (statSync(file).isFile()) files.set("/b3-ir/" + name.replaceAll("\\", "/"), readFileSync(file));
  }
  const log = [];
  const server = http.createServer((request, response) => {
    log.push(`${request.method} ${request.url}`);
    let { pathname } = new URL(request.url, "http://x");
    if (pathname === "/b3-ir/") pathname += "index.html";
    const content = files.get(pathname);
    if (request.method !== "GET" || !content) return response.writeHead(404).end();
    response.writeHead(200, { "Content-Type": TYPES[path.extname(pathname)] || "application/octet-stream", "Cache-Control": "max-age=600" });
    response.end(content);
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  return { url: `http://127.0.0.1:${server.address().port}/b3-ir/`, log, files, close: () => { server.closeAllConnections(); server.close(); } };
}

async function open(page, url) {
  const start = Date.now();
  await page.goto(url, { waitUntil: "domcontentloaded" });
  await page.waitForFunction("document.documentElement.dataset.b3ir", { timeout: 120_000 });
  check(await page.evaluate("document.documentElement.dataset.b3ir") === "ready", `page ready in ${Date.now() - start} ms`, page.messages.join("\n"));
}

async function sameAnswers(page) {
  const cases = JSON.parse(readFileSync(path.join(reference, "reference.json"), "utf8"));
  for (const [name, expected] of Object.entries(cases)) {
    const got = await page.evaluate(async ({ route, request }) => {
      const reply = await window.b3irAnswer(route, JSON.stringify(request));
      return { status: reply.status, answer: await reply.json() };
    }, expected);
    check(got.status === expected.status && isDeepStrictEqual(got.answer, expected.answer), `same as installed: ${name}`, JSON.stringify(got).slice(0, 600));
  }
}

async function scrollEnds(page) {
  let still = 0;
  for (let last = NaN; still < 5; await sleep(100)) {
    const now = await page.evaluate("scrollY");
    still = now === last ? still + 1 : 0;
    last = now;
  }
}

async function pageWorks(page) {
  // The area ignores the mouse until the disclaimer is accepted; the script click goes around it.
  await page.evaluate("document.querySelector('#demo').click()");
  check(/termo/.test(await page.$eval("#error", (e) => e.textContent)), "the disclaimer is required");
  await scrollEnds(page); // the message scrolls smoothly to the box, and a click would miss it
  await page.click("#aceite");
  await page.waitForFunction("!document.querySelector('#drop').classList.contains('locked')", { timeout: 10_000 });
  await page.click("#demo");
  await page.waitForFunction("result", { timeout: 60_000 });
  check((await page.$eval("#v-mensal", (e) => e.textContent.replace(/\s/g, " "))).includes("R$ 91,81"), "the example shows its DARF");
  // Through the real file picker, twice: the second pick of the same file must work too.
  for (const time of ["first", "second"]) {
    await page.evaluate("result = null");
    await (await page.$("#pickFiles")).uploadFile(path.join(reference, "note.pdf"));
    await page.waitForFunction("result || document.querySelector('#error').textContent", { timeout: 60_000 });
    const cost = await page.evaluate("result?.posicoes[0]?.total_cost");
    check(cost === "3006.30", `PDF note picked, ${time} time`, String(cost));
  }
  await page.evaluate("show('conferencia')");
  const folder = mkdtempSync(path.join(os.tmpdir(), "b3ir-download-"));
  const devtools = await page.createCDPSession();
  await devtools.send("Browser.setDownloadBehavior", { behavior: "allow", downloadPath: folder });
  await page.evaluate("show('anual')");
  await page.evaluate("call('pacote', { arquivos: files, ano: 2026 }).then((zip) => download('p.zip', zip, 'application/zip'))");
  for (let i = 0; i < 40 && !existsSync(path.join(folder, "p.zip")); i += 1) await sleep(100);
  const zip = path.join(folder, "p.zip");
  check(existsSync(zip) && readFileSync(zip).subarray(0, 2).toString() === "PK", "the accountant package downloads");
  rmSync(folder, { recursive: true, force: true });
}

async function guidesWork(browser, page, url) {
  const links = await page.$$eval("#guias a", (all) => all.map((a) => [a.getAttribute("href"), a.target]));
  check(links.length > 0 && links.every(([, target]) => target === "_blank"), "guides open in another tab");
  const guide = await browser.newPage();
  const messages = [];
  guide.on("console", (message) => messages.push(message.text()));
  await guide.setViewport({ width: 360, height: 740 });
  for (const [href] of links) {
    const reply = await guide.goto(url + href);
    const wide = await guide.evaluate("document.documentElement.scrollWidth > innerWidth");
    const others = await guide.$$eval('a[href$=".html"]', (all) => all.map((a) => a.getAttribute("href")));
    const known = others.length === links.length - 1 && others.every((name) => links.some(([other]) => other === "guias/" + name));
    check(reply.ok() && !wide && known && !messages.length, `guide ${href}`, JSON.stringify({ wide, others, messages }));
  }
  await guide.close();
}

// Every way a page has to send data, tried from inside the page after the seal.
async function nothingLeaves(page, own, foreign) {
  const before = own.log.length;
  const outcome = await page.evaluate(async (target) => {
    const results = {};
    const attempt = async (name, action) => {
      const late = new Promise((resolve) => setTimeout(() => resolve("no answer"), 1500));
      try { results[name] = String(await Promise.race([action(), late])); } catch (error) { results[name] = `blocked: ${error.name}`; }
    };
    const element = (tag, attributes) => () => new Promise((resolve, reject) => {
      const node = Object.assign(document.createElement(tag), attributes);
      node.onload = () => resolve("LOADED");
      node.onerror = () => reject(new Error());
      document.body.append(node);
    });
    await Promise.all([
      attempt("fetch", () => fetch(target + "/fetch").then(() => "SENT")),
      attempt("fetch own site", () => fetch("wheels.json?d=1").then(() => "SENT")),
      attempt("post own site", () => fetch("x", { method: "POST", body: "d" }).then(() => "SENT")),
      attempt("beacon", async () => navigator.sendBeacon(target + "/beacon", "d")),
      attempt("websocket", () => new Promise((resolve, reject) => {
        const socket = new WebSocket(target.replace("http", "ws"));
        socket.onopen = () => resolve("OPEN"); socket.onerror = () => reject(new Error());
      })),
      attempt("eventsource", () => new Promise((resolve, reject) => {
        const events = new EventSource(target + "/events");
        events.onopen = () => resolve("OPEN"); events.onerror = () => reject(new Error());
      })),
      attempt("image", element("img", { src: target + "/image" })),
      attempt("script", element("script", { src: target + "/script" })),
      attempt("own script", element("script", { src: "runtime.mjs?d=1" })),
      attempt("style", element("link", { rel: "stylesheet", href: target + "/style" })),
      // A blocked frame still "loads" an error page; the server log below tells the difference.
      attempt("frame", () => element("iframe", { src: target + "/frame" })().then(() => "no answer")),
      attempt("worker", async () => { new Worker(target + "/worker"); return "no answer"; }),
      attempt("form", async () => {
        const form = Object.assign(document.createElement("form"), { action: target + "/form", method: "POST" });
        document.body.append(form); form.submit(); return "no answer";
      }),
      attempt("webrtc", async () => { new RTCPeerConnection(); return "OPEN"; }),
    ]);
    return results;
  }, foreign.url);
  await sleep(500);
  check(!Object.values(outcome).some((r) => /SENT|OPEN|LOADED/.test(r)), "every way out is blocked", JSON.stringify(outcome));
  check(foreign.log.length === 0, "nothing reached another server", foreign.log.join());
  check(own.log.length === before, "nothing reached the site's own server", own.log.slice(before).join());
  await fetch(foreign.url + "/control");
  check(foreign.log.length === 1, "the other server does log what reaches it");
  check(own.log.every((line) => line.startsWith("GET ")), "the site only ever gets GET requests");
}

// Publishes a new version while the browser has a copy of the present one.
async function updates(page, own) {
  const content = Buffer.concat([own.files.get("/b3-ir/index.html"), Buffer.from("<!-- next -->")]);
  const hash = (data) => `sha256-${createHash("sha256").update(data).digest("base64")}`;
  const worker = own.files.get("/b3-ir/sw.js").toString();
  const next = worker.replace(hash(own.files.get("/b3-ir/index.html")), hash(content)).replace(/"b3-ir-\w+"/, '"b3-ir-next"');
  check(next.includes(hash(content)), "the worker lists the hash of the page");
  own.files.set("/b3-ir/index.html", content);
  own.files.set("/b3-ir/sw.js", Buffer.from(next));
  await open(page, own.url);
  await page.waitForFunction("navigator.serviceWorker.getRegistration().then((r) => Boolean(r?.waiting))", { timeout: 30_000 });
  await open(page, own.url);
  check((await page.content()).includes("<!-- next -->"), "the next visit gets the new version");
  check((await page.evaluate("caches.keys()")).join() === "b3-ir-next", "the old copy is gone");
}

const own = await serve(site);
const foreign = await serve(reference);
foreign.url = foreign.url.replace("/b3-ir/", "");
const profile = mkdtempSync(path.join(os.tmpdir(), "b3ir-chrome-"));
const browser = await puppeteer.launch({ executablePath: CHROME, userDataDir: profile, args: process.env.CI ? ["--no-sandbox"] : [] });
try {
  const page = await browser.newPage();
  page.messages = [];
  if (process.env.CPU_SLOWDOWN) await page.emulateCPUThrottling(Number(process.env.CPU_SLOWDOWN));
  page.on("console", (message) => page.messages.push(message.text()));
  page.on("pageerror", (error) => page.messages.push(`page error: ${error.message}`));
  await open(page, own.url);
  check(!page.messages.some((m) => /page error|Refused|violates/i.test(m)), "loads without errors", page.messages.join("\n"));
  await sameAnswers(page);
  await pageWorks(page);
  await guidesWork(browser, page, own.url);
  await nothingLeaves(page, own, foreign);
  await page.evaluate("navigator.serviceWorker.ready.then(() => 1)");
  await updates(page, own);
  own.close();
  await open(page, own.url);
  await sameAnswers(page);
  await guidesWork(browser, page, own.url);
  check(true, "works with the server off");
} finally {
  await browser.close();
  foreign.close();
  own.close();
  try { rmSync(profile, { recursive: true, force: true }); } catch { /* Chrome may still hold it */ }
}
console.log(failures ? `${failures} failed` : "all passed");
process.exit(failures ? 1 : 0);
