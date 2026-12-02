// Loads studio/index.html into jsdom with its scripts and a working localStorage.
const fs = require('fs'), path = require('path');
const { JSDOM } = require('jsdom');
const dir = path.resolve(__dirname, '..', 'studio');

function loadStudio(opts) {
  opts = opts || {};
  const html = fs.readFileSync(path.join(dir, 'index.html'), 'utf8').replace(/<script src="[^"]*"><\/script>/g, '');
  const dom = opts.dom || new JSDOM(html, { runScripts: 'outside-only', pretendToBeVisual: true, url: 'http://localhost/' });
  const w = dom.window;
  if (opts.storage) for (const k in opts.storage) w.localStorage.setItem(k, opts.storage[k]);
  for (const f of ['core.js', 'store.js', 'tutorials.js', 'app.js']) w.eval(fs.readFileSync(path.join(dir, f), 'utf8'));
  return { dom, w, $: (id) => w.document.getElementById(id) };
}
const tick = (ms) => new Promise((r) => setTimeout(r, ms || 0));
// click a button in the open modal by its label
async function modalClick(h, label) {
  const b = [...h.w.document.querySelectorAll('#mButtons button')].find((x) => x.textContent === label);
  if (!b) throw new Error('no modal button ' + label + ' in: ' + [...h.w.document.querySelectorAll('#mButtons button')].map((x) => x.textContent));
  b.click(); await tick(5);
}
const modalOpen = (h) => !h.$('modal').hidden;
module.exports = { loadStudio, tick, modalClick, modalOpen };
