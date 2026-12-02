// studio/store.js against an in-memory Storage, including damaged data.
const { Store, cleanName, KEYS } = require('../studio/store.js');
let fail = 0, ran = 0;
const check = (n, ok, d) => { ran++; if (!ok) fail++; console.log((ok ? 'ok   ' : 'FAIL ') + n + (ok ? '' : '  got: ' + d)); };
const mem = (init) => { const m = Object.assign({}, init); return { m, getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); }, removeItem: (k) => { delete m[k]; } }; };

let s = new Store(mem());
check('empty library', s.list().length === 0);
check('put returns true', s.put('door', 'text A') === true);
check('get round trip', s.get('door') === 'text A');
check('get missing is null', s.get('nope') === null);
check('has', s.has('door') && !s.has('window'));
s.put('door', 'text B'); check('put overwrites', s.get('door') === 'text B' && s.list().length === 1);
check('empty name refused', s.put('   ', 'x') === false && s.list().length === 1);
check('name is trimmed and capped', cleanName('  ' + 'x'.repeat(100) + ' ').length === 60);
check('control characters removed', cleanName('a\nb\u0000c') === 'a b c');
s.put('light', 'L');
check('rename', s.rename('light', 'lamp') && s.get('lamp') === 'L' && s.get('light') === null);
check('rename onto an existing name refused', s.rename('lamp', 'door') === false && s.get('door') === 'text B' && s.get('lamp') === 'L');
check('rename missing refused', s.rename('ghost', 'x') === false);
check('rename to itself ok', s.rename('lamp', 'lamp') === true);
check('remove', s.remove('lamp') && !s.has('lamp') && s.remove('lamp') === false);
check('uniqueName free', s.uniqueName('fresh') === 'fresh');
check('uniqueName counts up', s.uniqueName('door') === 'door-2' && (s.put('door-2', 'x'), s.uniqueName('door') === 'door-3'));
check('names like __proto__ are plain keys', (s.put('__proto__', 'p'), s.get('__proto__') === 'p' && s.has('__proto__') && ({}).p === undefined));

// newest first
let t = new Store(mem());
t.put('a', '1'); t.storage.m[KEYS.dialogs] = JSON.stringify({ a: { text: '1', saved: '2026-01-01T00:00:00Z' }, b: { text: '2', saved: '2026-02-01T00:00:00Z' } });
check('list is newest first', t.list().map((x) => x.name).join() === 'b,a', t.list().map((x) => x.name));

// session and progress
s.setSession('door', 'S'); check('session round trip', JSON.stringify(s.getSession()) === '{"name":"door","text":"S"}');
s.clearSession(); check('session cleared', s.getSession() === null);
check('progress default', JSON.stringify(s.getProgress()) === '{"current":null,"done":{}}');
s.setProgress({ current: { id: 'x', step: 2 }, done: { a: true } });
check('progress round trip', s.getProgress().current.step === 2 && s.getProgress().done.a === true);

// damaged data never throws
for (const bad of ['{not json', 'null', '"str"', '42', '[1,2]', '{"a":5}', '{"a":{"text":7}}']) {
  const d = new Store(mem({ [KEYS.dialogs]: bad, [KEYS.session]: bad, [KEYS.progress]: bad }));
  let ok = true, why = '';
  try { d.list(); d.get('a'); d.has('a'); d.getSession(); d.getProgress(); d.put('x', 'y'); d.uniqueName('a'); }
  catch (e) { ok = false; why = e.message; }
  check('damaged data tolerated: ' + bad, ok, why);
}
check('put works after damage', (() => { const d = new Store(mem({ [KEYS.dialogs]: '{bad' })); return d.put('a', 'b') && d.get('a') === 'b'; })());

// failing storage
const full = { getItem: () => null, setItem: () => { throw new Error('QuotaExceeded'); }, removeItem: () => {} };
const f = new Store(full);
check('quota failure reported, not thrown', f.put('a', 'b') === false && f.ok === false);
console.log(fail ? 'studio store FAILED' : 'studio store ok (' + ran + ' checks)');
process.exit(fail ? 1 : 0);
