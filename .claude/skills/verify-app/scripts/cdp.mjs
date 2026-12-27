// Small driver for a headless Chrome on a debugging port. No packages needed (Node 22+).
// Start Chrome first, see SKILL.md. Usage: import { open } from "./cdp.mjs"; const p = await open("http://localhost:8765/");
import { writeFileSync } from "node:fs";

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export async function open(url, { port = 9333, width = 1280, height = 900 } = {}) {
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let id = 0;
  const waiting = new Map();
  const console_ = [], requests = [], loads = [];
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { const w = waiting.get(m.id); waiting.delete(m.id); m.error ? w[1](new Error(m.error.message)) : w[0](m.result); return; }
    if (m.method === "Runtime.consoleAPICalled") console_.push(`${m.params.type}: ${m.params.args.map((a) => a.value ?? a.description).join(" ")}`);
    if (m.method === "Runtime.exceptionThrown") console_.push(`exception: ${m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text}`);
    if (m.method === "Log.entryAdded") console_.push(`${m.params.entry.level}: ${m.params.entry.text} ${m.params.entry.url ?? ""}`);
    if (m.method === "Network.requestWillBeSent") requests.push({ id: m.params.requestId, method: m.params.request.method, url: m.params.request.url });
    if (m.method === "Network.responseReceived") { const r = requests.findLast((q) => q.id === m.params.requestId); if (r) r.status = m.params.response.status; }
    if (m.method === "Page.loadEventFired") loads.push(1);
  };
  const send = (method, params = {}) => new Promise((res, rej) => { waiting.set(++id, [res, rej]); ws.send(JSON.stringify({ id, method, params })); });
  const p = {
    send, console: console_, requests,
    async js(expression) {
      const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
      return r.result.value;
    },
    async until(expression, ms = 60000) {
      const end = Date.now() + ms;
      while (Date.now() < end) { if (await p.js(expression)) return true; await sleep(50); }
      throw new Error(`timeout: ${expression}`);
    },
    size: (w, h, mobile = false) => send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile }),
    async shot(path, { full = false, selector } = {}) {
      const params = { format: "png" };
      if (full || selector) {
        const b = await p.js(selector
          ? `(()=>{const r=document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect();return {x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height}})()`
          : `({x:0,y:0,width:document.documentElement.clientWidth,height:document.documentElement.scrollHeight})`);
        params.clip = { ...b, scale: 1 }; params.captureBeyondViewport = true;
      }
      writeFileSync(path, Buffer.from((await send("Page.captureScreenshot", params)).data, "base64"));
    },
    async click(selector) {
      const b = await p.js(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.scrollIntoView({block:"center"});const r=e.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()`);
      for (const type of ["mousePressed", "mouseReleased"]) await send("Input.dispatchMouseEvent", { type, ...b, button: "left", clickCount: 1 });
    },
    async key(key, { modifiers = 0, text } = {}) {
      const code = { Tab: 9, Enter: 13, Backspace: 8, ArrowDown: 40, ArrowUp: 38, Escape: 27, a: 65 }[key];
      const base = { key, code: key.length === 1 ? `Key${key.toUpperCase()}` : key, windowsVirtualKeyCode: code, modifiers };
      await send("Input.dispatchKeyEvent", { type: text ? "keyDown" : "rawKeyDown", ...base, text });
      await send("Input.dispatchKeyEvent", { type: "keyUp", ...base });
    },
    type: (text) => send("Input.insertText", { text }),
    async fill(selector, value) { await p.click(selector); await p.js(`document.querySelector(${JSON.stringify(selector)}).select()`); if (value === "") await p.key("Backspace"); else await p.type(String(value)); },
    // A <select> popup is not part of the page in headless Chrome, so set it and fire the event the page listens to.
    pick: (selector, value) => p.js(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});e.value=${JSON.stringify(value)};e.dispatchEvent(new Event("change",{bubbles:true}))})()`),
    async goto(u) { loads.length = 0; await send("Page.navigate", { url: u }); while (!loads.length) await sleep(20); },
    body: async (requestId) => (await send("Network.getResponseBody", { requestId })).body,
    close: async () => { await fetch(`http://127.0.0.1:${port}/json/close/${target.id}`); ws.close(); },
  };
  for (const d of ["Page", "Runtime", "Network", "Log"]) await send(`${d}.enable`);
  await p.size(width, height);
  await p.goto(url);
  return p;
}
