// The pretend Home Assistant: py/sim.py in Pyodide, away from the page so that the display stays fluid.
import { loadPyodide } from './pyodide/pyodide.mjs';

let sim, on = true, visible = true, broken = 0;
const say = (type, more = {}, move = []) => postMessage({ type, ...more }, move);
const bytes = p => { const b = p.toJs(); p.destroy(); return b; };

// The page brings the two archives, since some hosts give downloads to pages only.
const fetch0 = self.fetch.bind(self), brought = {};
self.fetch = (u, o) => { const b = brought[String(u?.url ?? u).split('/').pop()]; return b ? Promise.resolve(new Response(b)) : fetch0(u, o); };

async function start(kept, archives) {
  Object.assign(brought, archives);
  const url = new URL('pyodide/', import.meta.url).href;
  const py = await loadPyodide({ indexURL: url });
  await py.loadPackage(url + 'pillow-12.2.0-cp314-cp314-pyemscripten_2026_0_wasm32.whl', { checkIntegrity: false, messageCallback() {} });
  const files = await (await fetch(new URL('start/files.json', import.meta.url))).json();
  py.FS.mkdirTree('/demo/py/lametric'); py.FS.mkdirTree('/demo/py/start');
  await Promise.all(files.map(async f => {
    const b = new Uint8Array(await (await fetch(new URL(f, import.meta.url))).arrayBuffer());
    py.FS.writeFile('/demo/' + (f.startsWith('start/') ? 'py/' + f : f), b);
  }));
  const first = await (await fetch(new URL('start/start.json', import.meta.url))).text();
  py.runPython('import sys; sys.path.insert(0, "/demo/py")');
  sim = py.pyimport('sim');
  try { sim.resume(first, kept || ''); } catch (e) { console.error(e); sim.resume(first, ''); }
  tell(); say('ready'); setInterval(paint, 66);
}
function tell() {
  const v = sim.flush();
  if (v !== '{}') say('values', { v: JSON.parse(v) });
}
function paint() {
  if (!on || !visible || broken > 5) return;
  try { const b = bytes(sim.light.frame()); broken = 0; say('light', { b }, [b.buffer]); } catch (e) { broken++; console.error(e); }
}
onmessage = ({ data: m }) => {
  if (m.type === 'start') return start(m.kept, m.archives).catch(e => say('failed', { why: String(e) }));
  if (m.type === 'visible') { visible = m.v; return; }
  if (m.type === 'picture') {
    const p = sim.picture(m.name);
    if (!p) return say('picture', { id: m.id });
    const [w, h, b] = p.toJs(); p.destroy();
    return say('picture', { id: m.id, w, h, b });
  }
  try {
    if (m.type === 'call') sim.call(m.service, m.data);
    if (m.type === 'reset') { sim.first(); }
  } catch (e) { console.error(e); }
  broken = 0; tell(); say('keep', { v: sim.keep() });
};
