// Drives studio/index.html headlessly with jsdom: load, step, send events,
// go back, run a script, hit a breakpoint, draw a state and a transition,
// and load the subdialog example.  Usage: node studio_ui_test.js  (needs jsdom)
const fs = require('fs'), path = require('path');
const { JSDOM } = require('jsdom');
const dir = path.resolve(__dirname, '..', 'studio');
const html = fs.readFileSync(path.join(dir, 'index.html'), 'utf8').replace(/<script src="[^"]*"><\/script>/g, '');
const dom = new JSDOM(html, { runScripts: 'outside-only', pretendToBeVisual: true });
const w = dom.window;
w.eval(fs.readFileSync(path.join(dir, 'core.js'), 'utf8'));
w.eval(fs.readFileSync(path.join(dir, 'app.js'), 'utf8'));
const $ = (id) => w.document.getElementById(id);
const status = () => $('status').textContent;
const evButtons = () => [...w.document.querySelectorAll('#events button')].map((b) => b.textContent);
const send = (n) => [...w.document.querySelectorAll('#events button')].find((b) => b.textContent === n).click();
let fail = 0, ran = 0;
const check = (name, ok, detail) => { ran++; if (!ok) fail++; console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : '  got: ' + detail)); };
const nodes = () => [...w.document.querySelectorAll('.node text')].map((t) => t.textContent);

check('turnstile drawn', nodes().join() === 'After-Init,Locked,Unlocked,Defaults', nodes());
check('starts on Ok', /Next event: Ok/.test(status()), status());
$('sStep').click();
check('Ok step reaches Locked', /State Locked\. Waiting/.test(status()), status());
check('event buttons include defaults', evButtons().join() === 'Coin,Push,Quit', evButtons());
check('current state highlighted', w.document.querySelector('.node.cur text').textContent === 'Locked');
send('Coin'); check('Coin unlocks', /State Unlocked/.test(status()), status());
send('Push'); check('Push locks', /State Locked/.test(status()), status());
$('sBack').click(); check('back restores Unlocked', /State Unlocked/.test(status()), status());
$('sBack').click(); $('sBack').click();
check('back to the start', $('sBack').disabled && /Next event: Ok/.test(status()), status());
$('sReset').click(); $('script').value = 'Coin, Push, Push, Quit'; $('sRun').click();
check('script runs to termination', /Terminated in state Locked/.test(status()), status());
check('trace ends with the terminate module', /Terminate-The-Program\s*$/.test($('trace').textContent));
$('sReset').click(); w.LiberoStudio.breakpoints.add('unlocked'); $('script').value = 'Push, Coin, Quit'; $('sRun').click();
check('breakpoint stops the run', /Unlocked.*Stopped at a breakpoint/.test(status()), status());
w.LiberoStudio.breakpoints.clear();
$('sReset').click(); $('script').value = 'Bogus'; $('sRun').click();
check('unknown script event is reported', /not in the dialog/.test(status()), status());

// drawing: add a state and a transition through the toolbar and canvas
$('script').value = '';
$('mState').click();
const svg = $('canvas');
svg.dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true, clientX: 400, clientY: 300 }));
check('state added', nodes().includes('State-1'), nodes());
$('mEdge').click();
const nodeEls = () => [...w.document.querySelectorAll('g.node')];
const byName = (n) => nodeEls().find((g) => g.textContent === n);
byName('Unlocked').dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true }));
byName('State-1').dispatchEvent(new w.MouseEvent('pointerdown', { bubbles: true }));
const m = w.LiberoStudio.model;
const un = m.states.find((s) => s.name === 'Unlocked');
check('transition added', un.events.some((e) => e.next === 'State-1'), JSON.stringify(un.events));
check('tool returns to select', $('mSelect').classList.contains('on'));
check('source text shows the new state', /State-1/.test($('source').value) && /-> State-1/.test($('source').value));
$('sReset').click(); $('sStep').click();
check('new transition is runnable', (() => { send('Coin'); return evButtons().includes('Event-1'); })(), evButtons());
send('Event-1'); check('runs into the new state', /State State-1/.test(status()), status());

// text editing: apply a dialog with an error, then the call/return example
$('source').value = 'A:\n  (--) Ok\n';
$('bApply').click();
check('parse error shown', /missing '->'/.test($('errors').textContent), $('errors').textContent);
w.LiberoStudio.loadText(fs.readFileSync(path.join(__dirname, 'dialogs/subcall.l'), 'utf8'));
$('sReset').click(); $('script').value = 'Go, Done, Quit'; $('sRun').click();
check('call and return run', /Terminated/.test(status()), status());
$('sReset').click(); $('script').value = 'Go'; $('sRun').click();
check('call stack is shown', /call stack: Outer/.test(status()), status());
console.log(fail ? 'studio ui FAILED' : 'studio ui ok (' + ran + ' checks)');
process.exit(fail ? 1 : 0);
