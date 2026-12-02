// Tests studio/core.js against the real tools.  Usage: node studio_test.js <lr>
// For each dialog: the flattened model must equal `lr -export=json`
// (by names), every run lrsim.py generates must trace identically, and
// writeDialog must round-trip and still be accepted by lr.
const fs = require('fs'), os = require('os'), path = require('path');
const { execFileSync, spawnSync } = require('child_process');
const core = require('../studio/core.js');

const lr = path.resolve(process.argv[2]);
const src = path.dirname(lr);
const root = path.resolve(__dirname, '..');
const dialogs = [
  'tests/dialogs/turnstile.l', 'tests/dialogs/subcall.l', 'src/lrcalcd.l',
  'src/lrevald.l', 'src/lrloadd.l', 'src/lrcoded.l', 'tests/regress/other-event-removal.l',
  'tests/regress/superstate-no-events.l',
].map((p) => path.join(root, p));
let fail = 0, ran = 0;
const check = (name, ok, detail) => {
  ran++; if (!ok) fail++;
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : '\n' + String(detail).slice(0, 700)));
};
const k = core.key;

function lrExport(dialogPath, dir) {
  const base = path.basename(dialogPath, '.l');
  fs.copyFileSync(dialogPath, path.join(dir, base + '.l'));
  const r = spawnSync(lr, ['-path=' + src, '-export=json', base], { cwd: dir, stdin: 'ignore' });
  if (r.status !== 0) return null;
  return JSON.parse(fs.readFileSync(path.join(dir, base + '.json'), 'utf8'));
}
const flat = (ir) => {
  const n = (list, i) => k(list[i].name);
  return ir.transitions.map((t) => [n(ir.states, t.state), n(ir.events, t.event),
    n(ir.states, t.next), t.modules.map((m) => n(ir.modules, m)).join(',')].join('|')).sort();
};

for (const d of dialogs) {
  const name = path.basename(d);
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-'));
  const text = fs.readFileSync(d, 'latin1');
  const { model, errors } = core.parseDialog(text);
  check(name + ' parses', errors.length === 0, JSON.stringify(errors));
  const { ir, errors: ierr } = core.toIR(model);
  const ref = lrExport(d, dir);
  check(name + ' lr export', ref !== null, 'lr failed');
  if (!ref) continue;
  const a = flat(ir), b = flat(ref);
  check(name + ' same transitions as lr', JSON.stringify(a) === JSON.stringify(b),
    'only js: ' + a.filter((x) => !b.includes(x)).slice(0, 3) + '\nonly lr: ' + b.filter((x) => !a.includes(x)).slice(0, 3));
  check(name + ' same defaults state',
    (ir.defaults_state === null) === (ref.defaults_state === null));

  // traces: lrsim.py is the oracle; runs are in lr's numbering, so map by name
  const jsonPath = path.join(dir, path.basename(d, '.l') + '.json');
  const runs = JSON.parse(execFileSync('python3', [path.join(root, 'tools/lrsim.py'), jsonPath, '--coverage']));
  const m = new core.Machine(ir);
  let bad = '';
  runs.forEach((r, i) => {
    const toJs = (n) => m.eventNumber(ref.events[n].name);
    const want = execFileSync('python3', [path.join(root, 'tools/lrsim.py'), jsonPath,
      '--trace', r.script.join(','), '--init', String(r.init)]).toString().split('\n');
    const got = m.trace(r.script.map(toJs), toJs(r.init));
    const norm = (x) => x.map((l) => l.trimEnd()).join('\n').trim();
    if (norm(want) !== norm(got) && !bad) bad = 'run ' + i + '\nwant ' + norm(want).slice(0, 300) + '\ngot  ' + norm(got).slice(0, 300);
  });
  check(name + ' traces match lrsim (' + runs.length + ' runs)', !bad, bad);

  // writer: round trip, then lr must still accept it and export the same machine
  const out = core.writeDialog(model);
  const again = core.parseDialog(out);
  const rt = core.toIR(again.model).ir;
  check(name + ' write/parse round trip', again.errors.length === 0
    && JSON.stringify(flat(rt)) === JSON.stringify(a), JSON.stringify(again.errors));
  const wpath = path.join(dir, 'rewritten.l');
  fs.writeFileSync(wpath, out, 'latin1');
  const ref2 = lrExport(wpath, dir);
  check(name + ' lr accepts the written dialog', ref2 !== null
    && JSON.stringify(flat(ref2)) === JSON.stringify(b), 'lr rejected or differs');
}
// the layout comment must not trouble lr, and must survive a round trip
{
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'studio-'));
  const { model } = core.parseDialog(fs.readFileSync(path.join(root, 'tests/dialogs/turnstile.l'), 'latin1'));
  model.layout = { Locked: [10, 20], Unlocked: [30, 40] };
  const text = core.writeDialog(model);
  const back = core.parseDialog(text);
  check('layout comment round trip', JSON.stringify(back.model.layout) === JSON.stringify(model.layout) && back.errors.length === 0);
  const p = path.join(dir, 'laid.l'); fs.writeFileSync(p, text);
  check('lr accepts the layout comment', lrExport(p, dir) !== null, 'lr rejected');
}
console.log(fail ? 'studio FAILED' : 'studio ok (' + ran + ' checks)');
process.exit(fail ? 1 : 0);
