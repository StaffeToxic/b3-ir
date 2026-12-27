// Takes the images of the README from the built site, with the files of readme_images.py.
// usage: node browser/readme_images.mjs SITE FILES IMAGES          (pictures; CHROME=path, if not found)
//        node browser/readme_images.mjs SITE FILES --demo FRAMES
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import http from "node:http";
import path from "node:path";
import puppeteer from "puppeteer-core";

const [site, files, images, frames] = process.argv.slice(2);
const onlyDemo = images === "--demo";
const CHROME = [process.env.CHROME, "/usr/bin/google-chrome", "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].find((file) => file && existsSync(file));
const TYPES = { ".html": "text/html; charset=utf-8", ".mjs": "text/javascript", ".js": "text/javascript", ".json": "application/json", ".wasm": "application/wasm" };
const VIEWS = { resumo: 1115, darfs: 1118, conferencia: 900, declaracao: 900, criptoativos: 900, exterior: 910, simulacao: 900 };
const TAB = { declaracao: "anual", criptoativos: "cripto" };
const uploads = readdirSync(files).map((name) => path.join(files, name));
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const server = http.createServer((request, response) => {
  const name = decodeURIComponent(new URL(request.url, "http://x").pathname);
  const file = path.join(site, name === "/" ? "index.html" : name);
  if (!existsSync(file) || !statSync(file).isFile()) return response.writeHead(404).end();
  response.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
  response.end(readFileSync(file));
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const browser = await puppeteer.launch({ executablePath: CHROME, args: ["--lang=pt-BR"], env: { ...process.env, LANG: "pt_BR.UTF-8" } });

async function load(theme, viewport) {
  const context = await browser.createBrowserContext();
  const page = await context.newPage();
  await page.setViewport(viewport);
  await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }, { name: "prefers-reduced-motion", value: "reduce" }]);
  await page.goto(`http://127.0.0.1:${server.address().port}/`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction("document.documentElement.dataset.b3ir", { timeout: 60_000 });
  return page;
}
async function analyze(page, chosen = uploads) {
  await (await page.$("#pickFiles")).uploadFile(...chosen);
  await page.waitForFunction("result", { timeout: 30_000 });
  await page.evaluate("document.querySelector('.bar').style.display = 'none'");
}
async function simulate(page) {
  await page.evaluate(() => document.querySelectorAll(".scenario").forEach((form, i) => {
    form.elements.ticker.value = "ITSA4"; form.elements.quantidade.value = i ? "1400" : "1500"; form.elements.preco.value = "14,00";
  }));
}
const answered = (page) => page.waitForFunction("document.querySelector('#simAnswer').textContent", { timeout: 30_000 });

async function pictures(theme, suffix) {
  const page = await load(theme, { width: 1200, height: 1300, deviceScaleFactor: 2 });
  await page.evaluate("aceite.click()");
  await analyze(page);
  for (const [name, height] of Object.entries(VIEWS)) {
    await page.evaluate((view) => show(view), TAB[name] || name);
    if (name === "simulacao") { await simulate(page); await page.click("#runSim"); await answered(page); }
    await page.evaluate("document.activeElement.blur()");
    const box = await (await page.$("#window")).boundingBox();
    const top = box.y + await page.evaluate("scrollY");
    await page.screenshot({
      path: path.join(images, `${name}-${suffix}.png`), captureBeyondViewport: true,
      clip: { x: box.x - 24, y: top - 24, width: box.width + 48, height: Math.min(box.height + 48, height) },
    });
  }
  await page.close();
}

// The card shown when the repository is shared: 1280x640.
async function social() {
  const page = await load("light", { width: 1200, height: 1300, deviceScaleFactor: 2 });
  await page.evaluate("aceite.click()");
  await analyze(page, uploads.filter((file) => /operacoes|movimentacao/.test(file)));
  const clip = await page.evaluate(() => {
    const all = [...document.querySelectorAll("#v-resumo > *")].filter((e) => /R\$|Proventos/.test(e.textContent)).slice(0, 2).map((e) => e.getBoundingClientRect());
    const top = all[0].top + scrollY - 14;
    return { x: all[0].left - 14, y: top, width: all[0].width + 28, height: all[1].bottom + scrollY - top + 14 };
  });
  const shot = await page.screenshot({ captureBeyondViewport: true, clip, encoding: "base64" });
  await page.goto("about:blank");
  await page.setViewport({ width: 1280, height: 640 });
  await page.setContent(`<style>
    body { margin: 0; height: 640px; background: #f5f8f7; font-family: "Segoe UI", system-ui, sans-serif; color: #171717; display: grid; grid-template-columns: 580px 520px; gap: 36px; padding: 0 72px; box-sizing: border-box; align-items: center; }
    .brand { display: flex; align-items: center; gap: 14px; font: 700 30px "Segoe UI", system-ui; }
    .brand i { width: 46px; height: 46px; border-radius: 13px; background: #0f7a5a; display: grid; place-items: center; }
    h1 { font-size: 53px; line-height: 1.08; letter-spacing: -1.8px; margin: 28px 0 18px; } p { font-size: 23px; line-height: 1.45; color: #5c5f5e; margin: 0 0 22px; }
    span { display: inline-block; background: #fff; border: 1px solid #dde3e1; border-radius: 99px; padding: 7px 15px; font-size: 17px; margin: 0 5px 8px 0; }
    img { width: 520px; border-radius: 20px; background: #fff; box-shadow: 0 24px 50px rgba(20,60,45,.14); }
  </style><div><div class="brand"><i><svg width="26" height="26" viewBox="0 0 16 16"><path d="M2 11l4-4.5 3 2.3L14 3" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg></i>b3-ir</div>
  <h1>Imposto da bolsa,<br>conferido linha a linha.</h1><p>Ações, FIIs, ETFs, opções, futuros, criptoativos e exterior: o DARF e o campo da declaração.</p>
  <span>Funciona no navegador</span><span>Seus arquivos não são enviados</span><span>Código aberto</span></div><img src="data:image/png;base64,${shot}">`, { waitUntil: "load" });
  await page.screenshot({ path: path.join(images, "social-preview.png") });
  await page.close();
}

async function demo() {
  const page = await load("light", { width: 1200, height: 800 });
  const times = [];
  const at = { x: 600, y: 700 };
  const frame = async (ms) => {
    const name = `${String(times.length).padStart(3, "0")}.png`;
    await page.screenshot({ path: path.join(frames, name), optimizeForSpeed: true });
    times.push([name, ms]);
  };
  const say = (text) => page.evaluate((words) => { document.querySelector("#demoText").textContent = words; }, text);
  const place = () => page.evaluate(({ x, y }) => { document.querySelector("#demoHand").style.transform = `translate(${x}px, ${y}px)`; }, at);
  // The hand goes to the element in a few steps, stops and clicks.
  const click = async (selector) => {
    const box = await (await page.$(selector)).boundingBox();
    const from = { ...at }, to = { x: box.x + Math.min(box.width / 2, 90), y: box.y + box.height / 2 };
    for (const part of [0.45, 0.85, 1]) {
      at.x = from.x + (to.x - from.x) * part; at.y = from.y + (to.y - from.y) * part;
      await place(); await frame(part === 1 ? 350 : 90);
    }
    await page.click(selector, { offset: { x: Math.min(box.width / 2, 90), y: box.height / 2 } });
  };
  const top = () => page.evaluate("document.querySelector('#window').scrollIntoView({ block: 'start', behavior: 'instant' }); scrollBy({ top: 60, behavior: 'instant' })");
  const scroll = async (by) => { for (let i = 0; i < 4; i += 1) { await page.evaluate((y) => scrollBy({ top: y, behavior: "instant" }), by / 4); await frame(110); } };
  await page.evaluate(() => {
    const layer = document.createElement("div");
    layer.innerHTML = `<div id="demoText" style="position:fixed;inset:auto 0 0 0;z-index:99;background:#171717;color:#fff;font:600 20px/56px system-ui;text-align:center"></div>
      <div id="demoHand" style="position:fixed;left:-11px;top:-11px;z-index:100;width:22px;height:22px;border-radius:50%;background:rgba(15,122,90,.45);border:2px solid #0f7a5a;pointer-events:none"></div>`;
    document.body.append(layer);
  });
  await say("1. Aceite o termo e abra seus arquivos"); await place(); await frame(1200);
  await click("#aceite"); await frame(900);
  await analyze(page); await top();
  await say("2. Veja o ano: imposto, isenção, prejuízo e proventos"); await frame(2200); await scroll(330); await frame(1500);
  await top(); await say("3. Confira cada DARF, com multa e juros"); await click("[data-view=darfs]"); await frame(1900); await scroll(260); await frame(1300);
  await top(); await say("4. Resolva o que falta antes de declarar"); await click("[data-view=conferencia]"); await frame(2100);
  await say("5. Copie cada valor para o campo certo da declaração"); await click("[data-view=anual]"); await frame(1500);
  await click("#v-anual [data-copy]"); await frame(1500);
  await top(); await say("6. Criptoativos: isenção e DARF próprios"); await click("[data-view=cripto]"); await frame(2200);
  await say("7. Investimentos no exterior: imposto uma vez por ano"); await click("[data-view=exterior]"); await frame(1600); await scroll(300); await frame(1300);
  await top(); await say("8. Simule uma venda antes de vender"); await click("[data-view=simulacao]"); await frame(700);
  await simulate(page); await frame(900); await click("#runSim"); await answered(page); await scroll(200); await frame(3000);
  writeFileSync(path.join(frames, "frames.json"), JSON.stringify(times));
  console.log(times.length, "frames", times.reduce((sum, [, ms]) => sum + ms, 0) / 1000, "s");
  await page.close();
}

try {
  mkdirSync(onlyDemo ? frames : images, { recursive: true });
  await (onlyDemo ? demo() : Promise.all([pictures("light", "claro"), pictures("dark", "escuro"), social()]));
} finally {
  await browser.close();
  server.close();
}
