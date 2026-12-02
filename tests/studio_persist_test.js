// Save, open, autosave and restore in the Studio page (jsdom).
const { loadStudio, tick, modalClick, modalOpen } = require('./studio_dom.js');
let fail = 0, ran = 0;
const check = (n, ok, d) => { ran++; if (!ok) fail++; console.log((ok ? 'ok   ' : 'FAIL ') + n + (ok ? '' : '  got: ' + d)); };
const names = (h) => h.w.LiberoStudio.model.states.map((s) => s.name).join();
const label = (h) => h.$('docName').textContent;
const snapshot = (h) => { const o = {}; for (let i = 0; i < h.w.localStorage.length; i++) { const k = h.w.localStorage.key(i); o[k] = h.w.localStorage.getItem(k); } return o; };
function reload(h) { h.w.LiberoStudio.flushSession(); return loadStudio({ storage: snapshot(h) }); }

(async () => {
  let h = loadStudio();
  const S = () => h.w.LiberoStudio;
  check('first visit shows the turnstile', names(h) === 'After-Init,Locked,Unlocked,Defaults', names(h));
  check('first visit offers the tutorial panel', !h.$('learnSec').hidden);
  check('starts clean and untitled', /Untitled/.test(label(h)) && !/unsaved/.test(label(h)), label(h));

  // save: asks for a name
  let p = S().saveDialog(); await tick(5);
  check('Save asks for a name', modalOpen(h) && h.$('mTitle').textContent === 'Save dialog');
  check('suggested name comes from -source', h.$('mBody').querySelector('input').value === 'turnstile');
  await modalClick(h, 'Save'); check('save resolves true', (await p) === true);
  check('library has the dialog', S().store.has('turnstile') && /Locked/.test(S().store.get('turnstile')));
  check('label shows it is saved', /turnstile/.test(label(h)) && /saved in this browser/.test(label(h)), label(h));

  // edit -> dirty -> save again without a prompt
  S().api.addState('Extra');
  check('edit marks the dialog unsaved', /unsaved/.test(label(h)), label(h));
  check('title shows an asterisk', /^\* turnstile/.test(h.w.document.title), h.w.document.title);
  p = S().saveDialog(); await tick(5);
  check('second Save does not prompt', !modalOpen(h) && (await p) === true);
  check('second Save stores the edit', /Extra/.test(S().store.get('turnstile')));
  check('after saving the edit the label is clean', !/unsaved/.test(label(h)) && !S().isDirty(), label(h));

  // autosave: edit without saving, reload, get the edit back as unsaved
  S().api.addState('Unsaved-Work');
  h = reload(h);
  check('reload restores the canvas', /Unsaved-Work/.test(names(h)), names(h));
  check('reload keeps the name', S().doc.name === 'turnstile');
  check('reload knows the work is unsaved', /unsaved/.test(label(h)), label(h));
  check('the library copy is untouched by autosave', !/Unsaved-Work/.test(S().store.get('turnstile')));

  // New with unsaved work: Cancel, then Discard
  p = S().newDialog(); await tick(5);
  check('New asks before discarding', modalOpen(h) && h.$('mTitle').textContent === 'Unsaved changes');
  await modalClick(h, 'Cancel'); await p;
  check('Cancel keeps the work', /Unsaved-Work/.test(names(h)));
  p = S().newDialog(); await tick(5); await modalClick(h, 'Discard'); await p;
  check('Discard starts a blank dialog', names(h) === 'After-Init', names(h));
  check('blank dialog is untitled and clean', /Untitled/.test(label(h)) && !/unsaved/.test(label(h)), label(h));

  // New with unsaved work: Save first
  S().api.addState('Keep-Me');
  p = S().newDialog(); await tick(5); await modalClick(h, 'Save'); await tick(5);
  check('Save-then-new asks for a name first', h.$('mTitle').textContent === 'Save dialog');
  h.$('mBody').querySelector('input').value = 'my work'; await modalClick(h, 'Save'); await p;
  check('the work was saved before replacing', /Keep-Me/.test(S().store.get('my work') || ''));
  check('and a blank dialog replaced it', names(h) === 'After-Init', names(h));

  // Save as an existing name asks to replace
  S().api.addState('Another');
  p = S().saveDialog(); await tick(5);
  h.$('mBody').querySelector('input').value = 'turnstile'; await modalClick(h, 'Save'); await tick(5);
  check('existing name asks to replace', h.$('mTitle').textContent === 'Replace?');
  await modalClick(h, 'Cancel'); check('declining the replace saves nothing', (await p) === false && !/Another/.test(S().store.get('turnstile')));

  // open from the library
  S().api.addState('Scratch');                       // dirty, so Open must guard too
  p = S().openDialogs(); await tick(5);
  check('Open lists saved dialogs', [...h.w.document.querySelectorAll('.libitem .nm')].map((x) => x.textContent).sort().join() === 'my work,turnstile',
    [...h.w.document.querySelectorAll('.libitem .nm')].map((x) => x.textContent));
  const row = [...h.w.document.querySelectorAll('.libitem')].find((r) => r.querySelector('.nm').textContent === 'turnstile');
  [...row.querySelectorAll('button')].find((b) => b.textContent === 'Open').click(); await tick(5);
  check('opening over unsaved work asks', h.$('mTitle').textContent === 'Unsaved changes');
  await modalClick(h, 'Discard'); await p; await tick(5);
  check('the chosen dialog is loaded', /Extra/.test(names(h)) && !/Scratch/.test(names(h)), names(h));
  check('loaded dialog is named and clean', /turnstile/.test(label(h)) && !/unsaved/.test(label(h)), label(h));

  // rename and delete in the list
  p = S().openDialogs(); await tick(5);
  let r2 = [...h.w.document.querySelectorAll('.libitem')].find((r) => r.querySelector('.nm').textContent === 'my work');
  [...r2.querySelectorAll('button')].find((b) => b.textContent === 'Rename').click();
  const inp = r2.querySelector('input'); inp.value = 'renamed';
  inp.dispatchEvent(new h.w.KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); await tick(5);
  check('rename works', S().store.has('renamed') && !S().store.has('my work'));
  r2 = [...h.w.document.querySelectorAll('.libitem')].find((r) => r.querySelector('.nm').textContent === 'renamed');
  const del = [...r2.querySelectorAll('button')].find((b) => b.textContent === 'Delete'); del.click();
  check('delete needs a second click', S().store.has('renamed') && del.textContent === 'Really delete?');
  del.click(); await tick(5);
  check('second click deletes', !S().store.has('renamed'));
  await modalClick(h, 'Close'); await p;

  // deleting the open dialog unnames it
  p = S().openDialogs(); await tick(5);
  const cur = [...h.w.document.querySelectorAll('.libitem')].find((r) => r.querySelector('.nm').textContent === 'turnstile');
  const d2 = [...cur.querySelectorAll('button')].find((b) => b.textContent === 'Delete'); d2.click(); d2.click(); await tick(5);
  check('deleting the open dialog makes it untitled', S().doc.name === '' && /Untitled|unsaved/.test(label(h)), label(h));
  await modalClick(h, 'Close'); await p;

  // open a file from disk
  const file = { name: 'door.l', text: async () => '-source=door\n\nAfter-Init:\n    (--) Ok -> Closed\nClosed:\n    (--) Open -> Closed\n' };
  S().loadText('-source=x\n\nAfter-Init:\n');
  await S().openFile(file); await tick(5);
  check('Open file loads it', names(h) === 'After-Init,Closed', names(h));
  check('file name is shown', /door\.l/.test(label(h)), label(h));
  p = S().saveDialog(); await tick(5);
  check('file base name is the suggested save name', h.$('mBody').querySelector('input').value === 'door');
  await modalClick(h, 'Cancel'); await p;
  await S().openFile({ name: 'bad.l', text: async () => 'Foo:\n  (--) Ok\n' }); await tick(5);
  check('a file with errors still opens, errors listed', /missing '->'/.test(h.$('errors').textContent), h.$('errors').textContent);

  // storage failures and damage
  const orig = h.w.Storage.prototype.setItem;
  h.w.Storage.prototype.setItem = function () { throw new Error('QuotaExceededError'); };
  S().api.addState('Big'); p = S().saveDialog(); await tick(5);
  if (h.$('mTitle').textContent === 'Save dialog') { await modalClick(h, 'Save'); await tick(5); }
  check('a failed write is reported', h.$('mTitle').textContent === 'Could not save', h.$('mTitle').textContent);
  await modalClick(h, 'OK'); check('and the dialog stays unsaved', (await p) === false && /unsaved/.test(label(h)), label(h));
  h.w.Storage.prototype.setItem = orig;
  const dmg = loadStudio({ storage: { 'libero.studio.session': '{broken', 'libero.studio.dialogs': 'nope', 'libero.studio.progress': '[' } });
  check('damaged storage falls back to the example', dmg.w.LiberoStudio.model.states.length === 4);
  const emptySession = loadStudio({ storage: { 'libero.studio.session': JSON.stringify({ name: '', text: '   ' }) } });
  check('a blank saved session falls back to the example', emptySession.w.LiberoStudio.model.states.length === 4);
  const gone = loadStudio({ storage: { 'libero.studio.session': JSON.stringify({ name: 'deleted', text: '-source=a\n\nAfter-Init:\n    (--) Ok ->\n' }) } });
  check('a session whose library entry vanished loads as unsaved', /unsaved/.test(gone.$('docName').textContent) || gone.w.LiberoStudio.doc.savedText !== '', gone.$('docName').textContent);

  console.log(fail ? 'studio persist FAILED' : 'studio persist ok (' + ran + ' checks)');
  process.exit(fail ? 1 : 0);
})();
