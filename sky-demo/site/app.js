// Page around the display: the light, touch, pictures and the way to the pretend Home Assistant.

const $ = id => document.getElementById(id), KEY = 'sky-demo-1';
const store = { get() { try { return localStorage.getItem(KEY); } catch { return null; } }, set(v) { try { v === null ? localStorage.removeItem(KEY) : localStorage.setItem(KEY, v); } catch {} } };
const start = await (await fetch('start/start.json')).json(), values = { ...start.values };

/* ------------------------------------------------ the light: 16 panels of 64 small triangles */
const [W, H] = start.size, sky = $('sky'), glow = $('glow'), c = sky.getContext('2d'), g = glow.getContext('2d');
const small = [];                    // corners and place in the picture of every small triangle
for (const [a, b, d] of start.panels) {
  const at = (i, j) => [a[0] + (b[0] - a[0]) * i / 8 + (d[0] - a[0]) * j / 8, a[1] + (b[1] - a[1]) * i / 8 + (d[1] - a[1]) * j / 8];
  const add = (...t) => { const x = (t[0][0] + t[1][0] + t[2][0]) / 3, y = (t[0][1] + t[1][1] + t[2][1]) / 3; small.push([t, (Math.floor(y) * W + Math.floor(x)) * 4]); };
  for (let i = 0; i < 8; i++) for (let j = 0; i + j < 8; j++) { add(at(i, j), at(i + 1, j), at(i, j + 1)); if (i + j < 7) add(at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)); }
}
let last = null, k = 1;
const state = () => { const [p, b, m] = values['sensor.demo_display_sky:main'].split('|'); return { on: p === 'on', bri: +b, mode: m }; };
function size() { const r = sky.clientWidth * Math.min(2, devicePixelRatio || 1); k = r / (W + 2); sky.width = Math.round(r); sky.height = Math.round(k * (H + 2)); light(); }
const glowing = new ImageData(W, H);
function light(b = last) {
  last = b;
  const { on, bri } = state(), f = on && b ? .18 + .82 * Math.pow(bri / 100, .7) : 0;
  c.setTransform(k, 0, 0, k, k, k); c.clearRect(-1, -1, W + 2, H + 2); c.lineWidth = .04;
  for (const [t, p] of small) {
    c.fillStyle = f ? `rgb(${22 + b[p] * f * .92},${22 + b[p + 1] * f * .92},${24 + b[p + 2] * f * .92})` : '#34343b';
    c.beginPath(); c.moveTo(...t[0]); c.lineTo(...t[1]); c.lineTo(...t[2]); c.closePath(); c.fill(); c.strokeStyle = f ? c.fillStyle : '#3b3b43'; c.stroke();
  }
  c.strokeStyle = '#17151c'; c.lineWidth = .22; c.lineJoin = 'round';
  for (const [a, q, d] of start.panels) { c.beginPath(); c.moveTo(...a); c.lineTo(...q); c.lineTo(...d); c.closePath(); c.stroke(); }
  glow.style.opacity = f * .55;
  if (f) { glowing.data.set(b); for (const i of dark) glowing.data[i] = 0; g.putImageData(glowing, 0, 0); }
}
const lit = new Set(small.map(s => s[1])), dark = []; for (let i = 0; i < W * H; i++) if (!lit.has(i * 4)) dark.push(i * 4 + 3);
glow.width = W; glow.height = H;
new ResizeObserver(size).observe(sky);

/* ------------------------------------------------ pictures: from the worker, else those that came with the page */
const worker = new Worker(new URL('worker.js', import.meta.url), { type: 'module' }), waiting = new Map(), queue = [];
let ready = false, asked = 0;
const send = m => ready ? worker.postMessage(m) : queue.push(m);
const loaded = {};
const load = name => loaded[name] ??= (async () => { const im = new Image(); im.src = 'start/' + name; await im.decode(); return im; })();
async function file(name) {          // the films of the effects lie side by side in one picture
  const no = name.match(/^fx_(\d+)/)?.[1], im = await load(no ? 'films.png' : name), w = no ? W : im.width;
  const x = new OffscreenCanvas(w, im.height).getContext('2d', { willReadFrequently: true }); x.drawImage(im, no ? W * (1 - no) : 0, 0);
  return { w, h: im.height, b: x.getImageData(0, 0, w, im.height).data };
}
async function picture(url) {
  const name = url.split('/').pop().split('?')[0].replace('.jpg', '.png');
  if (ready) { const id = ++asked, p = await new Promise(r => { waiting.set(id, r); worker.postMessage({ type: 'picture', id, name }); }); if (p.b) return p; }
  try { return await file(name); } catch { return null; }
}

/* ------------------------------------------------ the display */
const screen = $('screen'), s2 = screen.getContext('2d', { alpha: false }), shot = s2.createImageData(1024, 600), px = new Uint32Array(shot.data.buffer);
const c5 = Array.from({ length: 32 }, (_, i) => Math.round(i * 255 / 31)), c6 = Array.from({ length: 64 }, (_, i) => Math.round(i * 255 / 63));
const rgb = new Uint32Array(65536).map((_, v) => 0xff000000 | c5[v & 31] << 16 | c6[v >> 5 & 63] << 8 | c5[v >> 11]);
const num = ['number', 'number', 'number'];
const ui = {
  onReady() {}, onHome() { note('This arrow leads to the other pages of the display. The demo has the SKY pages only.'); },
  onFrame(p, a, b) { const f = ui.HEAPU16.subarray(p >> 1, (p >> 1) + 614400); for (let i = a * 1024, e = (b + 1) * 1024; i < e; i++) px[i] = rgb[f[i]]; s2.putImageData(shot, 0, 0, 0, a, 1024, b - a + 1); },
  onCall(service, data) { send({ type: 'call', service, data }); if (!ready) note('Still loading. Your tap is remembered and answered in a moment.'); },
  async onPicture(_, url) {
    const p = await picture(url);
    if (!p) return ui.ccall('w_picture', null, num, [0, 0, 0]);
    const n = p.w * p.h, at = ui._malloc(n * 2), o = ui.HEAPU16.subarray(at >> 1, (at >> 1) + n), b = p.b;
    for (let i = 0; i < n; i++) o[i] = (b[i * 4] >> 3) << 11 | (b[i * 4 + 1] >> 2) << 5 | b[i * 4 + 2] >> 3;
    ui.ccall('w_picture', null, num, [at, p.w, p.h]); ui._free(at);
  },
};
await createUI(ui);
ui.ccall('w_theme', null, ['number'], [0]);
const tell = (key, v) => { values[key] = v; ui.ccall('w_set', null, ['string', 'string'], [key, v]); };
// the rows of a page come before its name
const order = v => Object.entries(v).sort(([a], [b]) => b.includes(':') - a.includes(':'));
for (const [key, v] of order(start.values)) tell(key, v);

/* mouse and finger; the display can be shown turned by a quarter on a phone */
let turned = false;
function touch(e, down) {
  const r = screen.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
  const [u, v] = turned ? [y, 1 - x] : [x, y];
  ui.ccall('w_touch', null, num, [Math.max(0, Math.min(1023, u * 1024)) | 0, Math.max(0, Math.min(599, v * 600)) | 0, down]);
}
let held = null;
screen.addEventListener('pointerdown', e => { if (held !== null || e.button) return; held = e.pointerId; screen.setPointerCapture(held); touch(e, 1); e.preventDefault(); });
screen.addEventListener('pointermove', e => { if (e.pointerId === held) touch(e, 1); });
for (const n of ['pointerup', 'pointercancel']) screen.addEventListener(n, e => { if (e.pointerId === held) { held = null; up = [performance.now() + 30, e]; } });
let up = null;                       // a short tap is held long enough to be seen
screen.addEventListener('contextmenu', e => e.preventDefault());

let before = performance.now();
function step(now) {
  if (up && now > up[0]) { touch(up[1], 0); up = null; }
  const ms = Math.min(100, now - before); before = now;
  ui.ccall('w_step', null, ['number'], [ms | 0]); before -= ms - (ms | 0);
  requestAnimationFrame(step);
}
requestAnimationFrame(step);

/* ------------------------------------------------ from the pretend Home Assistant */
let film = null, film0 = performance.now();
file('fx_' + values['sensor.demo_display_sky_now'].padStart(2, '0') + '.png').then(f => { film = f; if (!ready) roll(); });
function roll() {                    // until Python is there: the short film of the preview
  if (ready || !film) return;
  const n = film.h / H, i = Math.floor((performance.now() - film0) / 66) % n;
  light(film.b.slice(i * W * H * 4, (i + 1) * W * H * 4)); setTimeout(roll, 66);
}
worker.onmessage = ({ data: m }) => {
  if (m.type === 'light') light(m.b);
  if (m.type === 'values') { for (const [key, v] of order(m.v)) tell(key, v); switches(); }
  if (m.type === 'picture') { waiting.get(m.id)?.(m); waiting.delete(m.id); }
  if (m.type === 'keep') store.set(m.v);
  if (m.type === 'ready') { ready = true; document.body.classList.add('ready'); for (const q of queue.splice(0)) worker.postMessage(q); }
  if (m.type === 'failed') { console.error(m.why); $('load').textContent = 'The simulation could not start in this browser. The pages can be looked at, but nothing answers.'; }
};
document.addEventListener('visibilitychange', () => worker.postMessage({ type: 'visible', v: !document.hidden }));

/* ------------------------------------------------ around it */
let away;
function note(t) { $('note').textContent = t; $('note').classList.add('on'); clearTimeout(away); away = setTimeout(() => $('note').classList.remove('on'), 4000); }
function switches() { const s = state(); $('power').setAttribute('aria-pressed', s.on); $('power').textContent = s.on ? 'Light on' : 'Light off'; if (document.activeElement !== $('bri')) $('bri').value = s.bri; light(); }
const sky_ = (what, value) => ui.onCall('script.demo_display_sky', JSON.stringify({ what, value: String(value), entity: '' }));
$('power').onclick = () => sky_('power', state().on ? 0 : 1);
$('bri').onchange = e => sky_('bri', e.target.value);
$('bri').oninput = e => { const p = values['sensor.demo_display_sky:main'].split('|'); p[1] = e.target.value; tell('sensor.demo_display_sky:main', p.join('|')); light(); };
$('theme').onclick = e => { const d = e.target.getAttribute('aria-pressed') !== 'true'; e.target.setAttribute('aria-pressed', d); ui.ccall('w_theme', null, ['number'], [+d]); };
$('reset').onclick = () => { store.set(null); send({ type: 'reset' }); note('Everything is back to the start.'); };
const full = v => { document.body.classList.toggle('full', v); fit(); };
function fit() { turned = document.body.classList.contains('full') && innerHeight > innerWidth; document.body.classList.toggle('turned', turned); }
$('big').onclick = () => full(true); $('close').onclick = () => full(false);
addEventListener('resize', fit); addEventListener('keydown', e => { if (e.key === 'Escape') full(false); });
switches();

const archives = {};
await Promise.all(['python_stdlib.zip', 'pillow-12.2.0-cp314-cp314-pyemscripten_2026_0_wasm32.whl'].map(async n => { archives[n] = await (await fetch('pyodide/' + n)).arrayBuffer(); })).catch(console.error);
worker.postMessage({ type: 'start', kept: store.get(), archives }, Object.values(archives));
