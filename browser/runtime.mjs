// Runs b3-ir inside the page (Pyodide). Takes the place of the local server: index.html calls
// window.b3irAnswer instead of fetch, and gets the same kind of Response.
const chip = document.querySelector("#chip span");
const promise = chip.textContent;
chip.textContent = "Preparando… na primeira visita, cerca de 24 MB";

const PYTHON = `
from datetime import datetime
from b3_ir.web.api import answer

def run(route, body):
    reply = answer(route, body.encode(), datetime.now().astimezone().date())
    return int(reply.status), reply.content_type, reply.content

import fitz, openpyxl
from b3_ir.catalog import load_catalog
load_catalog()
run
`;

// A new version downloaded in an earlier visit only takes over when every tab is closed. Ask
// for it now, before anything is loaded: a page never mixes files of two versions.
async function newestVersion() {
  const workers = navigator.serviceWorker;
  const waiting = workers?.controller && (await workers.getRegistration())?.waiting;
  if (!waiting) return;
  const changed = await new Promise((resolve) => {
    workers.addEventListener("controllerchange", () => resolve(true), { once: true });
    setTimeout(() => resolve(false), 3000);
    waiting.postMessage("activate");
  });
  if (!changed) return;
  location.reload();
  await new Promise(() => {});
}

async function boot() {
  await newestVersion().catch((e) => console.warn("sem atualização", e));
  const { loadPyodide } = await import("./pyodide/pyodide.mjs");
  const at = (path) => new URL(path, document.baseURI).href;
  const [python, wheels] = await Promise.all([
    loadPyodide({ indexURL: at("pyodide/") }),
    fetch("wheels.json").then((r) => r.json()),
  ]);
  // Compiled code needs loadPackage; the others only have to be unpacked.
  const compiled = (name) => name.includes("wasm32");
  await Promise.all(wheels.map(async (name) => {
    if (compiled(name)) return python.loadPackage(at("wheels/" + name), { checkIntegrity: false });
    const res = await fetch("wheels/" + name);
    if (!res.ok) throw new Error(name);
    python.unpackArchive(await res.arrayBuffer(), "wheel");
  }));
  const run = await python.runPythonAsync(PYTHON);
  // Offline copy, checked by hash. Registered now because the seal forbids it.
  await navigator.serviceWorker?.register("sw.js").catch((e) => console.warn("sem cópia offline", e));
  seal();
  return run;
}

// Policies only add up, so nothing on the page can undo this one: from here on it cannot
// connect anywhere, not even to its own site. Files are only read after it.
function seal() {
  const meta = document.createElement("meta");
  meta.httpEquiv = "Content-Security-Policy";
  meta.content = "connect-src 'none'; script-src 'none'; worker-src 'none'";
  document.head.append(meta);
  // Not covered by connect-src in every browser.
  for (const name of ["RTCPeerConnection", "webkitRTCPeerConnection", "WebTransport"]) {
    if (name in window) Object.defineProperty(window, name, { value: undefined, writable: false, configurable: false });
  }
}

const ready = boot();
ready.then(
  () => { chip.textContent = promise; document.documentElement.dataset.b3ir = "ready"; },
  (error) => {
    console.error(error);
    chip.textContent = "Não foi possível carregar o b3-ir";
    document.documentElement.dataset.b3ir = "failed";
  },
);

window.b3irAnswer = async (route, body) => {
  let run;
  try { run = await ready; } catch {
    throw new Error("Não foi possível carregar o b3-ir neste navegador. Recarregue a página ou use a versão para instalar.");
  }
  await new Promise((resolve) => setTimeout(resolve, 30)); // lets the page paint "Calculando…"
  const reply = run(route, body);
  const [status, type, content] = reply.toJs();
  reply.destroy();
  return new Response(content, { status, headers: { "Content-Type": type } });
};
