/*  Libero Studio: draw a dialog, run it, step through it.  Uses LiberoCore.  */
(function () {
  'use strict';
  const C = window.LiberoCore;
  const $ = (id) => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const key = C.key;

  const EXAMPLES = {
    'Turnstile': `-source=turnstile

After-Init:
    (--) Ok                  -> Locked
          + Get-Next-Input

Locked:
    (--) Coin                -> Unlocked
          + Count-Coin
    (--) Push                -> Locked
          + Count-Violation

Unlocked:
    (--) Coin                -> Unlocked
          + Count-Coin
    (--) Push                -> Locked

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
`,
    'Subdialog call': `-source=subcall

After-Init:
    (--) Ok                 -> Outer
          + Note-Start

Outer:
    (--) Go                 -> Inner
          + Dialog-Call
          + Note-Enter
    (--) Return             -> Outer
          + Note-Back
    (--) Quit               ->
          + Terminate-The-Program

Inner:
    (--) Done               -> Inner
          + Note-Leave
          + Dialog-Return

Defaults:
    (--) Error              ->
          + Note-Error
`,
  };

  /* ---- state ---------------------------------------------------------- */
  let model = { options: [], layout: {}, states: [] };
  let sel = null;                        // {kind:'state', s} | {kind:'edge', s, e}
  let mode = 'select';
  let edgeFrom = null;
  const view = { x: 0, y: 0, k: 1 };
  const breakpoints = new Set();          // state keys
  let sim = null;                         // see resetSim
  let machine = null, irErrors = [];
  let sourceDirty = false;

  const stateIndex = (name) => model.states.findIndex((s) => key(s.name) === key(name));

  /* ---- svg helpers ---------------------------------------------------- */
  function el(tag, attrs, parent, text) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs || {}) n.setAttribute(k, attrs[k]);
    if (text !== undefined) n.textContent = text;
    if (parent) parent.appendChild(n);
    return n;
  }
  const world = $('world');

  function applyView() {
    world.setAttribute('transform', 'translate(' + view.x + ',' + view.y + ') scale(' + view.k + ')');
  }

  /* ---- layout --------------------------------------------------------- */
  const NODE_H = 34;
  const nodeW = (name) => Math.max(70, name.length * 7.6 + 24);

  function autoLayout() {
    const have = (s) => model.layout[s.name];
    const missing = model.states.filter((s) => !have(s));
    if (!missing.length) return;
    const depth = new Map();
    if (model.states.length) {
      const queue = [0]; depth.set(0, 0);
      while (queue.length) {
        const n = queue.shift();
        for (const e of model.states[n].events) {
          const m = e.next ? stateIndex(e.next) : -1;
          if (m >= 0 && !depth.has(m)) { depth.set(m, depth.get(n) + 1); queue.push(m); }
        }
      }
    }
    let far = Math.max(0, ...depth.values());
    const rows = {};
    model.states.forEach((s, n) => {
      if (have(s)) return;
      let d = depth.has(n) ? depth.get(n) : ++far;
      rows[d] = (rows[d] || 0);
      model.layout[s.name] = [90 + d * 200, 70 + rows[d] * 90];
      rows[d]++;
    });
  }

  /* ---- geometry ------------------------------------------------------- */
  const pos = (s) => model.layout[s.name] || [0, 0];
  function edgePoint(s, tx, ty) {
    const [cx, cy] = pos(s);
    const hw = nodeW(s.name) / 2, hh = NODE_H / 2;
    const dx = tx - cx, dy = ty - cy;
    if (!dx && !dy) return [cx, cy];
    const t = Math.min(dx ? hw / Math.abs(dx) : Infinity, dy ? hh / Math.abs(dy) : Infinity);
    return [cx + dx * t, cy + dy * t];
  }

  /*  Edge groups: declared transitions bundled by (from, to).             */
  function groups() {
    const map = new Map();
    model.states.forEach((s, a) => s.events.forEach((e, ei) => {
      const b = e.next ? stateIndex(e.next) : a;
      if (b < 0) return;                 // unresolved next state: not drawn
      const k = a + '>' + b;
      if (!map.has(k)) map.set(k, { a, b, items: [] });
      map.get(k).items.push({ s: a, e: ei });
    }));
    return map;
  }

  /* ---- drawing -------------------------------------------------------- */
  function render() {
    autoLayout();
    while (world.firstChild) world.removeChild(world.firstChild);
    const gEdges = el('g', {}, world), gNodes = el('g', {}, world);
    const gs = groups();
    const lastT = sim && sim.lastT;
    const curState = sim && sim.started ? sim.cfg.state : -1;

    // inheritance hints
    model.states.forEach((s, a) => s.supers.forEach((sup) => {
      const b = stateIndex(sup);
      if (b < 0 || b === a) return;
      const [x1, y1] = pos(s), [x2, y2] = pos(model.states[b]);
      el('path', { class: 'inherit', d: 'M' + x1 + ',' + y1 + ' L' + x2 + ',' + y2 }, gEdges);
    }));

    for (const g of gs.values()) {
      const A = model.states[g.a], B = model.states[g.b];
      const reverse = g.a !== g.b && gs.has(g.b + '>' + g.a);
      const [ax, ay] = pos(A), [bx, by] = pos(B);
      let d, lx, ly;
      if (g.a === g.b) {
        const top = ay - NODE_H / 2;
        d = 'M' + (ax - 20) + ',' + top + ' C' + (ax - 50) + ',' + (top - 60) + ' ' + (ax + 50) + ',' + (top - 60) + ' ' + (ax + 20) + ',' + top;
        lx = ax; ly = top - 48;
      } else {
        const mx = (ax + bx) / 2, my = (ay + by) / 2;
        const dx = bx - ax, dy = by - ay, len = Math.hypot(dx, dy) || 1;
        const off = reverse ? 38 : 0;
        const qx = mx + (-dy / len) * off, qy = my + (dx / len) * off;
        const [sx, sy] = edgePoint(A, qx, qy), [ex, ey] = edgePoint(B, qx, qy);
        d = 'M' + sx + ',' + sy + ' Q' + qx + ',' + qy + ' ' + ex + ',' + ey;
        lx = 0.25 * sx + 0.5 * qx + 0.25 * ex; ly = 0.25 * sy + 0.5 * qy + 0.25 * ey;
      }
      const isSel = sel && sel.kind === 'edge' && g.items.some((i) => i.s === sel.s && i.e === sel.e);
      const isLast = lastT && lastT.state === g.a && lastT.next === g.b;
      const fromDefaults = key(A.name) === 'defaults';
      const grp = el('g', { class: 'edge' + (isSel ? ' sel' : '') + (isLast ? ' last' : '') }, gEdges);
      const mk = isLast ? 'arrowLast' : isSel ? 'arrowSel' : 'arrow';
      const vis = el('path', { class: 'vis', d, 'marker-end': 'url(#' + mk + ')' }, grp);
      if (fromDefaults) vis.setAttribute('stroke-dasharray', '6 4');
      const hit = el('path', { class: 'hit', d }, grp);
      hit.addEventListener('pointerdown', (ev) => { ev.stopPropagation(); selectEdge(g.items[0].s, g.items[0].e); });
      const n = g.items.length;
      g.items.forEach((it, i) => {
        const e = model.states[it.s].events[it.e];
        const t = el('text', { x: lx, y: ly + (i - (n - 1) / 2) * 14 }, grp,
          e.event + (e.modules.length ? '  (' + e.modules.length + ')' : ''));
        if (sel && sel.kind === 'edge' && sel.s === it.s && sel.e === it.e) t.setAttribute('class', 'sel');
        t.addEventListener('pointerdown', (ev) => { ev.stopPropagation(); selectEdge(it.s, it.e); });
      });
    }

    model.states.forEach((s, n) => {
      const [x, y] = pos(s), w = nodeW(s.name);
      const cls = 'node' + (key(s.name) === 'defaults' ? ' defaults' : '') +
        (sel && sel.kind === 'state' && sel.s === n ? ' sel' : '') + (curState === n ? ' cur' : '');
      const g = el('g', { class: cls, transform: 'translate(' + x + ',' + y + ')' }, gNodes);
      el('rect', { x: -w / 2, y: -NODE_H / 2, width: w, height: NODE_H, rx: 9 }, g);
      if (n === 0) el('rect', { x: -w / 2 + 3, y: -NODE_H / 2 + 3, width: w - 6, height: NODE_H - 6, rx: 6,
                               fill: 'none', stroke: '#445', 'stroke-width': 0.8 }, g);
      el('text', { x: 0, y: 0 }, g, s.name);
      if (breakpoints.has(key(s.name))) el('circle', { class: 'bp', cx: -w / 2 + 2, cy: -NODE_H / 2 + 2, r: 5 }, g);
      g.addEventListener('pointerdown', (ev) => nodeDown(ev, n));
    });
    if (model.states.length) {
      const [x, y] = pos(model.states[0]), w = nodeW(model.states[0].name);
      el('path', { d: 'M' + (x - w / 2 - 38) + ',' + y + ' L' + (x - w / 2 - 2) + ',' + y,
                   stroke: '#445', 'stroke-width': 1.4, 'marker-end': 'url(#arrow)' }, gEdges);
    }
    applyView();
    renderProps();
    learnUpdate();
  }

  /* ---- editing -------------------------------------------------------- */
  function changed(opts) {
    opts = opts || {};
    rebuildMachine();
    if (!opts.keepSim) resetSim();
    $('errors').textContent = '';
    writeSource();
    render();
    renderSim();
  }
  function writeSource() {
    if (!sourceDirty) $('source').value = C.writeDialog(model);
    touch();
  }

  function uniqueName(base, taken) {
    let n = 1, name;
    do { name = base + '-' + n++; } while (taken(name));
    return name;
  }
  function addState(x, y) {
    const name = uniqueName('State', (nm) => stateIndex(nm) >= 0);
    model.states.push({ name, supers: [], events: [] });
    model.layout[name] = [Math.round(x), Math.round(y)];
    selectState(model.states.length - 1, true);
    changed();
  }
  function addEdge(a, b) {
    const s = model.states[a];
    const name = uniqueName('Event', (nm) => s.events.some((e) => key(e.event) === key(nm)));
    s.events.push({ event: name, next: model.states[b].name, modules: [] });
    sel = { kind: 'edge', s: a, e: s.events.length - 1 };
    changed();
  }
  function deleteSel() {
    if (!sel) return;
    if (sel.kind === 'edge') model.states[sel.s].events.splice(sel.e, 1);
    else {
      const gone = model.states[sel.s].name;
      model.states.splice(sel.s, 1);
      delete model.layout[gone];
      breakpoints.delete(key(gone));
      for (const s of model.states) {
        s.events = s.events.filter((e) => !e.next || key(e.next) !== key(gone));
        s.supers = s.supers.filter((x) => key(x) !== key(gone));
      }
    }
    sel = null;
    changed();
  }
  function renameState(n, to) {
    to = to.trim();
    const old = model.states[n].name;
    if (!/^[A-Za-z0-9_-]+$/.test(to) || (stateIndex(to) >= 0 && stateIndex(to) !== n)) return false;
    for (const s of model.states) {
      for (const e of s.events) if (e.next && key(e.next) === key(old)) e.next = to;
      s.supers = s.supers.map((x) => key(x) === key(old) ? to : x);
    }
    model.layout[to] = model.layout[old]; if (to !== old) delete model.layout[old];
    if (breakpoints.delete(key(old))) breakpoints.add(key(to));
    model.states[n].name = to;
    return true;
  }

  function selectState(n, silent) { sel = { kind: 'state', s: n }; if (!silent) render(); }
  function selectEdge(s, e) { sel = { kind: 'edge', s, e }; render(); }

  /* ---- pointer handling ------------------------------------------------ */
  const svgEl = $('canvas');
  function toWorld(ev) {
    const r = svgEl.getBoundingClientRect();
    return [(ev.clientX - r.left - view.x) / view.k, (ev.clientY - r.top - view.y) / view.k];
  }
  let drag = null;
  function nodeDown(ev, n) {
    ev.stopPropagation();
    if (ev.altKey) { toggleBreakpoint(n); return; }
    if (mode === 'edge') {
      if (edgeFrom === null) { edgeFrom = n; selectState(n); hint('Now click the target state (or the same state for a loop).'); }
      else { const a = edgeFrom; edgeFrom = null; addEdge(a, n); setMode('select'); }
      return;
    }
    selectState(n);
    const [wx, wy] = toWorld(ev);
    const p = pos(model.states[n]);
    drag = { kind: 'node', n, dx: p[0] - wx, dy: p[1] - wy, moved: false };
    svgEl.setPointerCapture(ev.pointerId);
  }
  svgEl.addEventListener('pointerdown', (ev) => {
    if (mode === 'state') { const [x, y] = toWorld(ev); addState(x, y); setMode('select'); return; }
    if (mode === 'edge') { edgeFrom = null; hint(''); return; }
    sel = null; render();
    drag = { kind: 'pan', x: ev.clientX - view.x, y: ev.clientY - view.y };
    svgEl.setPointerCapture(ev.pointerId);
  });
  svgEl.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    if (drag.kind === 'pan') { view.x = ev.clientX - drag.x; view.y = ev.clientY - drag.y; applyView(); return; }
    const [wx, wy] = toWorld(ev);
    model.layout[model.states[drag.n].name] = [Math.round(wx + drag.dx), Math.round(wy + drag.dy)];
    drag.moved = true;
    render();
  });
  svgEl.addEventListener('pointerup', () => {
    if (drag && drag.kind === 'node' && drag.moved) { writeSource(); }
    drag = null;
  });
  svgEl.addEventListener('wheel', (ev) => {
    ev.preventDefault();
    const r = svgEl.getBoundingClientRect();
    const px = ev.clientX - r.left, py = ev.clientY - r.top;
    const k2 = Math.min(3, Math.max(0.25, view.k * (ev.deltaY < 0 ? 1.1 : 1 / 1.1)));
    view.x = px - (px - view.x) * (k2 / view.k);
    view.y = py - (py - view.y) * (k2 / view.k);
    view.k = k2; applyView();
  }, { passive: false });

  function fit() {
    if (!model.states.length) { view.x = 20; view.y = 20; view.k = 1; applyView(); return; }
    let x1 = 1e9, y1 = 1e9, x2 = -1e9, y2 = -1e9;
    for (const s of model.states) {
      const [x, y] = pos(s), w = nodeW(s.name);
      x1 = Math.min(x1, x - w / 2 - 50); x2 = Math.max(x2, x + w / 2 + 20);
      y1 = Math.min(y1, y - 90); y2 = Math.max(y2, y + 40);
    }
    const r = svgEl.getBoundingClientRect();
    view.k = Math.min(1.4, Math.max(0.25, Math.min(r.width / (x2 - x1), r.height / (y2 - y1))));
    view.x = (r.width - (x2 - x1) * view.k) / 2 - x1 * view.k;
    view.y = (r.height - (y2 - y1) * view.k) / 2 - y1 * view.k;
    applyView();
  }

  function hint(t) { $('hint').textContent = t; }
  function setMode(m) {
    mode = m; edgeFrom = null;
    for (const [id, name] of [['mSelect', 'select'], ['mState', 'state'], ['mEdge', 'edge']]) {
      $(id).classList.toggle('on', name === m);
    }
    hint(m === 'state' ? 'Click the canvas to place a state.' : m === 'edge' ? 'Click the source state.'
      : 'Drag states to move them. Alt-click a state to toggle a breakpoint. Wheel zooms, drag the background pans.');
  }
  $('mSelect').onclick = () => setMode('select');
  $('mState').onclick = () => setMode('state');
  $('mEdge').onclick = () => setMode('edge');
  $('bDelete').onclick = deleteSel;
  $('bFit').onclick = fit;
  document.addEventListener('keydown', (ev) => {
    if (/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
    if (ev.key === 'Delete' || ev.key === 'Backspace') { ev.preventDefault(); deleteSel(); }
    else if (ev.key === 'v') setMode('select');
    else if (ev.key === 's') setMode('state');
    else if (ev.key === 't') setMode('edge');
    else if (ev.key === 'Escape') setMode('select');
  });

  function toggleBreakpoint(n) {
    const k = key(model.states[n].name);
    if (!breakpoints.delete(k)) breakpoints.add(k);
    render();
  }

  /* ---- properties panel ----------------------------------------------- */
  function field(parent, label, input) {
    const l = document.createElement('label'); l.textContent = label; parent.appendChild(l);
    parent.appendChild(input); return input;
  }
  function textInput(value, onchange) {
    const i = document.createElement('input'); i.type = 'text'; i.value = value;
    i.addEventListener('change', () => onchange(i.value, i)); return i;
  }
  function renderProps() {
    const box = $('props');
    box.textContent = ''; box.className = '';
    if (!sel) { box.className = 'muted'; box.textContent = 'Nothing selected. Click a state or a transition label.'; return; }
    if (sel.kind === 'state') {
      const s = model.states[sel.s];
      field(box, 'State name', textInput(s.name, (v, inp) => {
        if (renameState(sel.s, v)) changed({ keepSim: true }); else inp.value = s.name;
      }));
      field(box, 'Inherits events from (comma separated)', textInput(s.supers.join(', '), (v) => {
        s.supers = v.split(',').map((x) => x.trim()).filter(Boolean); changed();
      }));
      const row = document.createElement('div'); row.className = 'row'; box.appendChild(row);
      const cb = document.createElement('input'); cb.type = 'checkbox';
      cb.checked = breakpoints.has(key(s.name));
      cb.onchange = () => toggleBreakpoint(sel.s);
      const lab = document.createElement('label'); lab.style.margin = 0;
      lab.appendChild(cb); lab.appendChild(document.createTextNode(' Breakpoint (Run stops here)'));
      row.appendChild(lab);
      const b = document.createElement('button'); b.textContent = 'Make first state';
      b.disabled = sel.s === 0;
      b.onclick = () => { const [st] = model.states.splice(sel.s, 1); model.states.unshift(st); sel = { kind: 'state', s: 0 }; changed(); };
      box.appendChild(b);
    } else {
      const s = model.states[sel.s], e = s.events[sel.e];
      const p = document.createElement('div'); p.className = 'muted'; p.textContent = 'In state ' + s.name; box.appendChild(p);
      field(box, 'Event', textInput(e.event, (v, inp) => {
        v = v.trim();
        if (!/^[A-Za-z0-9_$-]+$/.test(v) || s.events.some((x, i) => i !== sel.e && key(x.event) === key(v))) { inp.value = e.event; return; }
        e.event = v; changed();
      }));
      const next = document.createElement('select'); next.className = 'wide';
      const same = document.createElement('option'); same.value = ''; same.textContent = '(stay in this state)'; next.appendChild(same);
      for (const t of model.states) {
        const o = document.createElement('option'); o.value = t.name; o.textContent = t.name; next.appendChild(o);
      }
      next.value = e.next ? model.states[stateIndex(e.next)] ? model.states[stateIndex(e.next)].name : '' : '';
      next.onchange = () => { e.next = next.value; changed(); };
      field(box, 'Next state', next);
      const ta = document.createElement('textarea'); ta.rows = 5; ta.value = e.modules.join('\n'); ta.spellcheck = false;
      ta.onchange = () => {
        e.modules = ta.value.split('\n').map((x) => x.trim().replace(/^\+\s*/, '')).filter(Boolean); changed();
      };
      field(box, 'Modules, one per line (run in order)', ta);
    }
  }

  /* ---- machine and simulator ------------------------------------------- */
  function rebuildMachine() {
    const r = C.toIR(model);
    irErrors = r.errors;
    machine = r.ir.states.length ? new C.Machine(r.ir) : null;
    const sel2 = $('sInit'), old = sel2.value;
    sel2.textContent = '';
    if (machine) for (const e of machine.ir.events) {
      const o = document.createElement('option'); o.value = e.name; o.textContent = e.name; sel2.appendChild(o);
    }
    sel2.value = machine && machine.eventNumber(old) !== undefined ? old : (machine && machine.ok !== undefined ? 'Ok' : sel2.value);
  }
  function resetSim() {
    sim = { started: false, cfg: { state: 0, stack: [] }, next: null, history: [], log: [], done: false,
            error: '', lastT: null, scriptPos: 0, backs: 0 };
    if (!machine) return;
    const init = machine.eventNumber($('sInit').value);
    if (init === undefined) { sim.error = 'Nothing to run yet: a dialog starts with an Ok event, so give After-Init an Ok transition.'; return; }
    sim.started = true; sim.next = init;
  }
  const scriptEvents = () => $('script').value.split(',').map((x) => x.trim()).filter(Boolean);

  function simStep(forceEvent) {
    if (!sim || !sim.started || sim.done) return false;
    let ev = sim.next;
    const spBefore = sim.scriptPos;
    if (ev === null) {
      if (forceEvent !== undefined) ev = forceEvent;
      else {
        const sc = scriptEvents();
        if (sim.scriptPos >= sc.length) return false;
        const n = machine.eventNumber(sc[sim.scriptPos]);
        if (n === undefined) { sim.error = "Script event '" + sc[sim.scriptPos] + "' is not in the dialog."; return false; }
        ev = n; sim.scriptPos++;
      }
    }
    const r = machine.step(sim.cfg, ev);
    if (r.error) { sim.error = r.error; sim.scriptPos = spBefore; return false; }
    sim.error = '';
    sim.history.push({ cfg: sim.cfg, next: sim.next, logLen: sim.log.length, lastT: sim.lastT,
                       done: sim.done, scriptPos: spBefore });
    sim.log.push(...r.lines);
    sim.cfg = r.cfg; sim.lastT = r.transition;
    sim.next = r.next === C.TERMINATE ? null : r.next;
    if (r.next === C.TERMINATE) sim.done = true;
    return true;
  }
  function simBack() {
    if (!sim || !sim.history.length) return;
    const h = sim.history.pop();
    sim.cfg = h.cfg; sim.next = h.next; sim.log.length = h.logLen; sim.lastT = h.lastT;
    sim.done = h.done; sim.scriptPos = h.scriptPos; sim.error = ''; sim.backs++;
  }
  function simRun() {
    let guard = 0, stopped = '';
    while (guard++ < 20000) {
      if (!simStep()) break;
      if (sim.done) break;
      if (breakpoints.has(key(machine.ir.states[sim.cfg.state].name))) { stopped = 'Stopped at a breakpoint.'; break; }
    }
    if (guard > 20000) sim.error = 'Stopped after 20000 steps (is the dialog looping?).';
    return stopped;
  }

  function renderSim() {
    const st = $('status'), ev = $('events'), tr = $('trace');
    ev.textContent = '';
    const dis = !machine || !sim || !sim.started;
    for (const id of ['sBack', 'sStep', 'sRun']) $(id).disabled = dis;
    if (!machine) { st.className = 'status'; st.textContent = 'Add a state to begin.'; tr.textContent = ''; return; }
    $('sBack').disabled = dis || !sim.history.length;
    $('sStep').disabled = dis || sim.done;
    $('sRun').disabled = dis || sim.done;
    let msg = '';
    const stateName = machine.ir.states[sim.cfg.state].name;
    if (sim.error) { st.className = 'status err'; msg = sim.error; }
    else if (sim.done) { st.className = 'status done'; msg = 'Terminated in state ' + stateName + '.'; }
    else {
      st.className = 'status';
      msg = 'State ' + stateName + (sim.cfg.stack.length ? ', call stack: ' + sim.cfg.stack.map((n) => machine.ir.states[n].name).join(' > ') : '') +
        (sim.next !== null ? '. Next event: ' + machine.ir.events[sim.next].name + ' (press Step).' : '. Waiting for an event.');
    }
    if (irErrors.length) msg += '  [' + irErrors.join('; ') + ']';
    st.textContent = msg;
    if (sim.next === null && !sim.done && sim.started) {
      for (const n of machine.accepted(sim.cfg.state)) {
        const b = document.createElement('button'); b.className = 'evbtn';
        b.textContent = machine.ir.events[n].name;
        b.onclick = () => { simStep(n); renderAll(); };
        ev.appendChild(b);
      }
      if (!ev.childNodes.length) ev.textContent = 'No event is accepted here.';
    }
    tr.textContent = sim.log.join('\n').replace(/^\n/, '');
    tr.scrollTop = tr.scrollHeight;
    learnUpdate();
  }
  function renderAll() { render(); renderSim(); }

  $('sReset').onclick = () => { resetSim(); renderAll(); };
  $('sBack').onclick = () => { simBack(); renderAll(); };
  $('sStep').onclick = () => { simStep(); renderAll(); };
  $('sRun').onclick = () => { const stop = simRun(); renderAll(); if (stop) $('status').textContent += ' ' + stop; };
  $('sInit').onchange = () => { resetSim(); renderAll(); };

  /* ---- document, autosave, library ------------------------------------- */
  function pickStorage() {
    try {
      const t = '__libero_probe__';
      window.localStorage.setItem(t, '1'); window.localStorage.removeItem(t);
      return window.localStorage;
    } catch (e) {                          // storage disabled: keep a session-only copy
      const m = {};
      return { getItem: (k) => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); }, removeItem: (k) => { delete m[k]; } };
    }
  }
  const store = new window.LiberoStore.Store(pickStorage());
  const doc = { name: '', fileName: '', savedText: '' };
  const NEW_TEXT = '-source=dialog\n\nAfter-Init:\n    (--) Ok                  ->\n';
  const currentText = () => C.writeDialog(model);
  const isDirty = () => currentText() !== doc.savedText;
  const normalize = (t) => C.writeDialog(C.parseDialog(t).model);
  let autosaveTimer = null;

  function touch() {
    updateDocLabel();
    clearTimeout(autosaveTimer);
    autosaveTimer = setTimeout(flushSession, 300);
  }
  function flushSession() {
    clearTimeout(autosaveTimer); autosaveTimer = null;
    store.setSession(doc.name, currentText());
  }
  window.addEventListener('beforeunload', flushSession);

  function updateDocLabel() {
    const box = $('docName');
    box.textContent = '';
    const b = document.createElement('b');
    b.textContent = doc.name || doc.fileName || 'Untitled';
    box.appendChild(b);
    const dirty = isDirty();
    box.appendChild(document.createTextNode(
      dirty ? ' (unsaved changes)' : doc.name ? ' (saved in this browser)' : ''));
    document.title = (dirty ? '* ' : '') + b.textContent + ' - Libero Studio';
  }

  let toastTimer = null;
  function toast(msg) {
    const t = $('toast'); t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 2200);
  }

  /*  A modal question.  Resolves {id, value} with the clicked button's id
   *  ('cancel' for Escape).  o: {title, message, input, body(el, close), buttons}.  */
  function ask(o) {
    return new Promise((resolve) => {
      const m = $('modal'), body = $('mBody'), btns = $('mButtons');
      $('mTitle').textContent = o.title;
      body.textContent = ''; btns.textContent = '';
      let input = null, primary = 'cancel';
      for (const line of [].concat(o.message || [])) {
        const p = document.createElement('p'); p.textContent = line; body.appendChild(p);
      }
      if (o.input !== undefined) {
        input = document.createElement('input'); input.type = 'text'; input.value = o.input; input.maxLength = 60;
        body.appendChild(input);
      }
      const close = (id) => {
        m.hidden = true; document.removeEventListener('keydown', onKey, true);
        resolve({ id, value: input ? input.value : undefined });
      };
      function onKey(ev) {
        if (ev.key === 'Escape') { ev.stopPropagation(); close('cancel'); }
        else if (ev.key === 'Enter' && input && document.activeElement === input) { ev.preventDefault(); close(primary); }
      }
      if (o.body) o.body(body, close);
      for (const b of o.buttons || [{ id: 'ok', label: 'OK', primary: true }]) {
        const btn = document.createElement('button'); btn.textContent = b.label;
        if (b.primary) { btn.className = 'primary'; primary = b.id; }
        btn.onclick = () => close(b.id); btns.appendChild(btn);
      }
      document.addEventListener('keydown', onKey, true);
      m.hidden = false;
      if (input) { input.focus(); input.select(); }
    });
  }
  const okOnly = [{ id: 'ok', label: 'OK', primary: true }];

  const baseName = () => ((model.options.find((o) => /^-source=/.test(o)) || '').slice(8) || 'dialog');
  const suggestName = () => store.uniqueName(doc.fileName ? doc.fileName.replace(/\.[^.]*$/, '') : baseName());

  /*  Saves in the browser library.  Asks for a name the first time.  */
  async function saveDialog(asNew) {
    let name = doc.name;
    if (!name || asNew) {
      const r = await ask({ title: 'Save dialog', message: 'Name for this dialog in your browser library:',
        input: doc.name || suggestName(),
        buttons: [{ id: 'save', label: 'Save', primary: true }, { id: 'cancel', label: 'Cancel' }] });
      if (r.id !== 'save') return false;
      name = window.LiberoStore.cleanName(r.value);
      if (!name) { toast('Give the dialog a name.'); return false; }
      if (store.has(name) && name !== doc.name) {
        const o = await ask({ title: 'Replace?', message: '"' + name + '" already exists. Replace it?',
          buttons: [{ id: 'replace', label: 'Replace', primary: true }, { id: 'cancel', label: 'Cancel' }] });
        if (o.id !== 'replace') return false;
      }
    }
    const text = currentText();
    if (!store.put(name, text)) {
      await ask({ title: 'Could not save', buttons: okOnly,
        message: 'The browser refused the write (storage may be full or disabled). Use Export .l to keep a copy.' });
      return false;
    }
    doc.name = name; doc.savedText = text;
    flushSession(); updateDocLabel(); toast('Saved "' + name + '" in this browser.');
    return true;
  }

  /*  True when it is fine to replace the canvas.  */
  async function guardDirty(what) {
    if (!isDirty()) return true;
    const label = doc.name || doc.fileName || 'Untitled';
    const r = await ask({ title: 'Unsaved changes', message: '"' + label + '" has changes that are not saved. ' + what,
      buttons: [{ id: 'save', label: 'Save', primary: true }, { id: 'discard', label: 'Discard' }, { id: 'cancel', label: 'Cancel' }] });
    if (r.id === 'cancel') return false;
    if (r.id === 'save') return saveDialog(false);
    return true;
  }

  function loadText(text, opts) {
    opts = opts || {};
    const r = C.parseDialog(text);
    model = r.model; sel = null; sourceDirty = false; breakpoints.clear();
    doc.name = opts.name || ''; doc.fileName = opts.fileName || '';
    rebuildMachine(); resetSim(); autoLayout();
    doc.savedText = currentText();         // loaded text counts as saved
    writeSource(); render(); renderSim(); fit();
    $('errors').textContent = r.errors.map((e) => 'line ' + e.line + ': ' + e.msg).join('\n');
    return r.errors.length === 0;
  }

  $('bApply').onclick = () => {
    const r = C.parseDialog($('source').value);
    model = r.model; sel = null; sourceDirty = false;
    $('errors').textContent = r.errors.map((e) => 'line ' + e.line + ': ' + e.msg).join('\n');
    rebuildMachine(); resetSim(); renderAll(); touch();
  };
  $('source').addEventListener('input', () => { sourceDirty = true; });

  async function newDialog() { if (await guardDirty('A new dialog will replace it.')) loadText(NEW_TEXT); }

  async function openFile(f) {
    if (!f) return;
    const text = await f.text();
    if (await guardDirty('Opening the file will replace it.')) {
      const ok = loadText(text, { fileName: f.name });
      if (!ok) toast('Opened with parse errors: see the source panel.');
    }
  }

  async function openDialogs() {
    let chosen = null;
    await ask({
      title: 'Open', buttons: [{ id: 'cancel', label: 'Close' }],
      body: (body, close) => {
        const draw = () => {
          body.textContent = '';
          const items = store.list();
          if (!items.length) {
            const p = document.createElement('p'); p.className = 'muted';
            p.textContent = 'Nothing saved in this browser yet. Use Save to keep a dialog here.'; body.appendChild(p);
          }
          for (const it of items) {
            const row = document.createElement('div'); row.className = 'libitem';
            const nm = document.createElement('span'); nm.className = 'nm'; nm.textContent = it.name; row.appendChild(nm);
            const when = document.createElement('span'); when.className = 'when';
            when.textContent = it.saved ? new Date(it.saved).toLocaleString() : ''; row.appendChild(when);
            const mk = (label, fn) => { const b = document.createElement('button'); b.textContent = label; b.onclick = fn; row.appendChild(b); return b; };
            mk('Open', () => { chosen = { name: it.name }; close('open'); });
            mk('Rename', () => {
              const inp = document.createElement('input'); inp.type = 'text'; inp.value = it.name; inp.maxLength = 60;
              row.replaceChild(inp, nm); inp.focus(); inp.select();
              inp.onkeydown = (ev) => {
                ev.stopPropagation();
                if (ev.key === 'Escape') draw();
                if (ev.key === 'Enter') {
                  if (store.rename(it.name, inp.value)) { if (doc.name === it.name) doc.name = window.LiberoStore.cleanName(inp.value); updateDocLabel(); draw(); }
                  else toast('That name is empty or already used.');
                }
              };
            });
            const del = mk('Delete', () => {
              if (del.textContent === 'Delete') { del.textContent = 'Really delete?'; return; }
              store.remove(it.name);
              if (doc.name === it.name) { doc.name = ''; updateDocLabel(); }
              draw();
            });
            body.appendChild(row);
          }
          const f = document.createElement('div'); f.className = 'row';
          const b = document.createElement('button'); b.textContent = 'Open a .l file...';
          b.onclick = () => { chosen = { file: true }; close('file'); };
          f.appendChild(b); body.appendChild(f);
        };
        draw();
      },
    });
    if (!chosen) return;
    if (chosen.file) { $('file').click(); return; }
    const text = store.get(chosen.name);
    if (text === null) { toast('That dialog is gone.'); return; }
    if (await guardDirty('Opening another dialog will replace it.')) loadText(text, { name: chosen.name });
  }

  function download(name, text, type) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type: type || 'text/plain' }));
    a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  $('bNew').onclick = newDialog;
  $('bOpen').onclick = openDialogs;
  $('bSave').onclick = () => saveDialog(false);
  $('bExport').onclick = () => download(baseName() + '.l', currentText());
  $('bIR').onclick = () => download(baseName() + '.json', JSON.stringify(C.toIR(model).ir, null, 2), 'application/json');
  $('file').onchange = () => { const f = $('file').files[0]; $('file').value = ''; openFile(f); };
  const wrap = $('canvasWrap');
  wrap.addEventListener('dragover', (ev) => { ev.preventDefault(); });
  wrap.addEventListener('drop', (ev) => {
    ev.preventDefault();
    const f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
    openFile(f);
  });
  document.addEventListener('keydown', (ev) => {
    if (!(ev.ctrlKey || ev.metaKey) || $('modal').hidden === false) return;
    if (ev.key === 's') { ev.preventDefault(); saveDialog(false); }
    else if (ev.key === 'o') { ev.preventDefault(); openDialogs(); }
  });
  for (const name of Object.keys(EXAMPLES)) {
    const o = document.createElement('option'); o.value = name; o.textContent = name; $('examples').appendChild(o);
  }
  $('examples').onchange = async () => {
    const v = $('examples').value; $('examples').value = '';
    if (v && await guardDirty('Loading an example will replace it.')) loadText(EXAMPLES[v]);
  };

  /* ---- scripting api (tutorial solutions, tests) ------------------------ */
  const findState = (name) => model.states.find((s) => key(s.name) === key(name));
  const findEvent = (sn, en) => { const s = findState(sn); return s && s.events.find((e) => key(e.event) === key(en)); };
  const api = {
    addState(name) { if (!findState(name)) { model.states.push({ name, supers: [], events: [] }); changed(); } },
    addTransition(from, to, event, modules) {
      const s = findState(from);
      if (!s) throw new Error('no state ' + from);
      const t = to ? findState(to) : null;
      if (to && !t) throw new Error('no state ' + to);
      s.events.push({ event, next: t ? t.name : '', modules: (modules || []).slice() });
      changed();
    },
    setNext(sn, en, next) { findEvent(sn, en).next = next; changed(); },
    setModules(sn, en, mods) { findEvent(sn, en).modules = mods.slice(); changed(); },
    setSupers(sn, list) { findState(sn).supers = list.slice(); changed(); },
    reset() { resetSim(); renderAll(); },
    step() { simStep(); renderAll(); },
    send(name) {
      if (!sim || sim.next !== null) throw new Error('send: an event is already pending, call step() first');
      if (!simStep(machine.eventNumber(name))) throw new Error('send: ' + (sim.error || 'not possible'));
      renderAll();
    },
    back() { simBack(); renderAll(); },
    setScript(t) { $('script').value = t; },
    run() { simRun(); renderAll(); },
    toggleBreakpoint(name) { const n = model.states.findIndex((s) => key(s.name) === key(name)); if (n >= 0) toggleBreakpoint(n); },
  };

  /* ---- tutorials ---------------------------------------------------------- */
  const LESSONS = (window.LiberoTutorials || { LESSONS: [] }).LESSONS;
  let learn = null;                       // {id, step, passed: bool}
  let learnSig = '';
  const progress = store.getProgress();

  const lessonOf = (id) => LESSONS.find((l) => l.id === id);
  function checkContext() {
    return {
      model, sim, machine, breakpoints,
      st: findState, ev: findEvent,
      here: () => (machine && sim && sim.started ? machine.ir.states[sim.cfg.state].name : null),
      count: (t) => (sim ? sim.log.join('\n').split(t).length - 1 : 0),
      backs: () => (sim ? sim.backs : 0),
    };
  }
  function saveProgress() {
    progress.current = learn ? { id: learn.id, step: learn.step, passed: !!learn.passed } : null;
    store.setProgress(progress);
  }

  /*  Called after every render: latches a passing check and redraws the
   *  panel only when something it shows changed.                          */
  function learnUpdate() {
    if (!learn || $('learnSec').hidden) return;
    const step = lessonOf(learn.id).steps[learn.step];
    if (step.check && !learn.passed) {
      let ok = false;
      try { ok = !!step.check(checkContext()); } catch (e) { ok = false; }
      if (ok) { learn.passed = true; saveProgress(); }
    }
    const sig = learn.id + ':' + learn.step + ':' + learn.passed;
    if (sig !== learnSig) renderLearn();
  }

  function renderLearn() {
    const box = $('learn');
    box.textContent = '';
    const add = (tag, text, cls) => { const e = document.createElement(tag); if (cls) e.className = cls; e.textContent = text; box.appendChild(e); return e; };
    if (!learn) {
      learnSig = 'none';
      add('p', 'New to Libero? These short lessons teach it by doing: you draw and run real dialogs here, and each step checks your work.');
      const b = document.createElement('button'); b.className = 'primary'; b.textContent = 'Choose a lesson';
      b.onclick = showLessons; box.appendChild(b);
      return;
    }
    const lesson = lessonOf(learn.id), step = lesson.steps[learn.step];
    learnSig = learn.id + ':' + learn.step + ':' + learn.passed;
    add('div', lesson.title + '   Step ' + (learn.step + 1) + ' of ' + lesson.steps.length, 'progress');
    add('h3', step.title);
    for (const p of step.text) add('p', p);
    if (step.code) {
      const pre = add('pre', step.code);
      const cp = document.createElement('button'); cp.className = 'mini'; cp.textContent = 'copy';
      cp.onclick = () => { if (navigator.clipboard) navigator.clipboard.writeText(step.code).then(() => toast('Copied.'), () => toast('Copy failed.')); };
      box.appendChild(cp);
      void pre;
    }
    if (step.check) add('div', learn.passed ? 'Done. Well done.' : 'Waiting for you to do this step...', 'step-status' + (learn.passed ? ' ok' : ''));
    const row = document.createElement('div'); row.className = 'row'; box.appendChild(row);
    const mk = (label, fn, o) => { const b = document.createElement('button'); b.textContent = label; if (o && o.primary) b.className = 'primary'; if (o && o.off) b.disabled = true; b.onclick = fn; row.appendChild(b); return b; };
    const last = learn.step === lesson.steps.length - 1;
    mk('Back', () => { learn.step--; learn.passed = !lesson.steps[learn.step].check; saveProgress(); renderLearn(); }, { off: learn.step === 0 });
    mk(last ? 'Finish' : 'Next', () => (last ? finishLesson() : gotoStep(learn.step + 1)),
      { primary: true, off: !!step.check && !learn.passed });
    if (step.solve) mk('Show me', () => { step.solve(api); });
    mk('Lessons', showLessons);
  }
  function gotoStep(n) {
    const lesson = lessonOf(learn.id);
    learn.step = n; learn.passed = !lesson.steps[n].check;
    saveProgress(); renderLearn(); learnUpdate();
  }
  async function finishLesson() {
    progress.done[learn.id] = true;
    const idx = LESSONS.findIndex((l) => l.id === learn.id);
    const nextLesson = LESSONS[idx + 1];
    learn = null; saveProgress(); renderLearn();
    const r = await ask({ title: 'Lesson complete', message: 'Nicely done.',
      buttons: nextLesson ? [{ id: 'next', label: 'Next lesson: ' + nextLesson.title, primary: true }, { id: 'list', label: 'All lessons' }, { id: 'cancel', label: 'Close' }]
                          : [{ id: 'list', label: 'All lessons', primary: true }, { id: 'cancel', label: 'Close' }] });
    if (r.id === 'next') startLesson(nextLesson.id);
    else if (r.id === 'list') showLessons();
  }
  async function startLesson(id) {
    const lesson = lessonOf(id);
    if (!lesson) return;
    if (!(await guardDirty('A lesson replaces the dialog on the canvas.'))) return;
    loadText(lesson.start, {});
    learn = { id, step: 0, passed: !lesson.steps[0].check };
    $('learnSec').hidden = false;
    saveProgress(); renderLearn(); learnUpdate();
  }
  async function showLessons() {
    let chosen = null;
    await ask({
      title: 'Tutorials', buttons: [{ id: 'cancel', label: 'Close' }],
      body: (body, close) => {
        for (const l of LESSONS) {
          const card = document.createElement('div'); card.className = 'lessoncard';
          const h = document.createElement('div'); h.textContent = l.title; h.style.fontWeight = '600'; card.appendChild(h);
          const sm = document.createElement('div'); sm.className = 'muted'; sm.textContent = l.summary; card.appendChild(sm);
          const st = document.createElement('div');
          if (progress.done[l.id]) { st.className = 'done'; st.textContent = 'Completed'; card.appendChild(st); }
          else if (progress.current && progress.current.id === l.id) { st.textContent = 'In progress (step ' + (progress.current.step + 1) + ')'; card.appendChild(st); }
          card.onclick = () => { chosen = l.id; close('start'); };
          body.appendChild(card);
        }
      },
    });
    if (chosen) startLesson(chosen);
  }
  $('bLearn').onclick = () => {
    if (learn) $('learnSec').hidden = !$('learnSec').hidden;
    else if ($('learnSec').hidden) { $('learnSec').hidden = false; renderLearn(); }
    else $('learnSec').hidden = true;
    if (!$('learnSec').hidden) { learnSig = ''; learnUpdate(); if (!learn) renderLearn(); }
  };
  $('lClose').onclick = () => { $('learnSec').hidden = true; };

  /* ---- start ----------------------------------------------------------- */
  window.LiberoStudio = {                 // for tests and scripting
    loadText, api, store, doc, saveDialog, newDialog, openFile, openDialogs, startLesson, isDirty,
    flushSession, currentText,
    get model() { return model; }, get sim() { return sim; }, get learn() { return learn; },
    get machine() { return machine; }, breakpoints,
  };
  setMode('select');
  const session = store.getSession();
  if (session && session.text.trim()) {
    loadText(session.text, { name: session.name });
    if (session.name && store.has(session.name)) doc.savedText = normalize(store.get(session.name));
    updateDocLabel();
  } else loadText(EXAMPLES['Turnstile']);
  if (progress.current && lessonOf(progress.current.id)) {
    const c = progress.current, lesson = lessonOf(c.id);
    learn = { id: c.id, step: Math.min(c.step, lesson.steps.length - 1), passed: !!c.passed || !lesson.steps[Math.min(c.step, lesson.steps.length - 1)].check };
    $('learnSec').hidden = false; renderLearn(); learnUpdate();
  } else if (!session) { $('learnSec').hidden = false; renderLearn(); }
})();
