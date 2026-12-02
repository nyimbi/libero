// Every tutorial, end to end in jsdom.  Usage: node studio_tutorial_test.js <lr>
// For each lesson: its start dialog and its finished dialog are accepted by lr;
// each step with a check is NOT already satisfied when you arrive, Next is
// locked until it is, "Show me" satisfies it, and Next then advances.
const fs = require('fs'), os = require('os'), path = require('path');
const { spawnSync } = require('child_process');
const { loadStudio, tick, modalClick, modalOpen } = require('./studio_dom.js');
const { LESSONS } = require('../studio/tutorials.js');
const lr = process.argv[2] && path.resolve(process.argv[2]);
let fail = 0, ran = 0;
const check = (n, ok, d) => { ran++; if (!ok) fail++; console.log((ok ? 'ok   ' : 'FAIL ') + n + (ok ? '' : '  got: ' + d)); };

function lrAccepts(text) {
  if (!lr) return true;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'tut-'));
  fs.writeFileSync(path.join(dir, 'lesson.l'), text);
  return spawnSync(lr, ['-path=' + path.dirname(lr), '-export=json', 'lesson'], { cwd: dir, stdin: 'ignore' }).status === 0;
}
const btn = (h, label) => [...h.w.document.querySelectorAll('#learn button')].find((b) => b.textContent === label);

(async () => {
  const all = JSON.stringify(LESSONS);
  check('no em or en dashes in lesson text', !/[–—]/.test(all));
  check('lesson ids are unique', new Set(LESSONS.map((l) => l.id)).size === LESSONS.length);

  for (const lesson of LESSONS) {
    const h = loadStudio();
    const S = h.w.LiberoStudio;
    const tag = lesson.id;
    await S.startLesson(lesson.id); await tick(5);
    check(tag + ' start dialog parses and lr accepts it', lrAccepts(S.currentText()) && S.model.states.length >= 1);
    for (let i = 0; i < lesson.steps.length; i++) {
      const step = lesson.steps[i];
      const ctx = tag + ' step ' + (i + 1);
      check(ctx + ' is the one shown', h.$('learn').textContent.includes(step.title), h.$('learn').textContent.slice(0, 60));
      const last = i === lesson.steps.length - 1;
      const next = btn(h, last ? 'Finish' : 'Next');
      if (step.check) {
        check(ctx + ' starts unsolved, Next locked', S.learn.passed === false && next.disabled === true, JSON.stringify(S.learn));
        check(ctx + ' has a Show me', !!btn(h, 'Show me'));
        btn(h, 'Show me').click(); await tick(5);
        check(ctx + ' Show me solves it', S.learn.passed === true && /Done/.test(h.$('learn').textContent), h.$('learn').textContent.slice(0, 120));
      } else {
        check(ctx + ' is reading: Next open', next.disabled === false);
      }
      if (last) {
        check(tag + ' finished dialog is accepted by lr', lrAccepts(S.currentText()));
        const nb = btn(h, 'Finish'); nb.click(); await tick(5);
        check(tag + ' finishing opens the completion dialog', modalOpen(h) && h.$('mTitle').textContent === 'Lesson complete');
        check(tag + ' is marked done', S.store.getProgress().done[lesson.id] === true);
        await modalClick(h, 'Close');
      } else {
        // a latched pass survives the next edit resetting the sim: advance
        btn(h, 'Next').click(); await tick(5);
        check(ctx + ' Next advances', S.learn.step === i + 1, JSON.stringify(S.learn));
      }
    }
  }

  // Back goes to the previous step, progress survives a reload
  {
    const h = loadStudio(); const S = h.w.LiberoStudio;
    await S.startLesson('meet'); await tick(5);
    check('Back is off on the first step', btn(h, 'Back').disabled === true);
    btn(h, 'Next').click(); await tick(5);                       // reading step 1 -> step 2
    btn(h, 'Back').click(); await tick(5);
    check('Back returns to the previous step', S.learn.step === 0);
    btn(h, 'Next').click(); await tick(5);
    btn(h, 'Show me').click(); await tick(5);
    const snap = {}; for (let i = 0; i < h.w.localStorage.length; i++) snap[h.w.localStorage.key(i)] = h.w.localStorage.getItem(h.w.localStorage.key(i));
    S.flushSession();
    const h2 = loadStudio({ storage: snap });
    check('reload resumes the lesson at the same step', h2.w.LiberoStudio.learn && h2.w.LiberoStudio.learn.id === 'meet' && h2.w.LiberoStudio.learn.step === 1,
      JSON.stringify(h2.w.LiberoStudio.learn));
    check('and remembers the step was passed', h2.w.LiberoStudio.learn.passed === true);
    check('the tutorial panel is shown on reload', !h2.$('learnSec').hidden);
    // hiding the panel keeps progress; the button brings it back
    h2.$('lClose').click(); check('hide', h2.$('learnSec').hidden);
    h2.$('bLearn').click(); check('Tutorials button shows it again', !h2.$('learnSec').hidden && h2.w.LiberoStudio.learn !== null);
  }

  // starting a lesson over unsaved work is guarded
  {
    const h = loadStudio(); const S = h.w.LiberoStudio;
    S.api.addState('Precious');
    const p = S.startLesson('draw'); await tick(5);
    check('starting a lesson asks about unsaved work', h.$('mTitle').textContent === 'Unsaved changes');
    await modalClick(h, 'Cancel'); await p;
    check('cancelling keeps the work and starts nothing', /Precious/.test(S.model.states.map((s) => s.name).join()) && S.learn === null);
  }
  console.log(fail ? 'studio tutorials FAILED' : 'studio tutorials ok (' + ran + ' checks)');
  process.exit(fail ? 1 : 0);
})();
