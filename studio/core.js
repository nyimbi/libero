/*  Libero Studio core: parse and write .l dialogs, flatten them to the IR
 *  that `lr -export=json` produces, and run them.  No DOM, no dependencies;
 *  loaded by index.html and by tests/studio_test.js.
 *
 *  Model: { options: ["-source=x", ...], layout: {State: [x, y]},
 *           states: [{name, supers: [name], events: [{event, next, modules: []}]}] }
 *  `next` is "" when the dialog says `->` with no state (stay in the state).
 */
(function (root) {
  'use strict';

  const key = (s) => s.toLowerCase().replace(/-/g, '_');
  const LAYOUT_TAG = '!studio:';

  /* ---- parsing ------------------------------------------------------- */

  function parseDialog(text) {
    const model = { options: [], layout: {}, states: [] };
    const errors = [];
    const tokens = [];                     // {t, line}
    text.split(/\r?\n/).forEach((raw, i) => {
      let line = raw.trim();
      if (!line) return;
      if (line.startsWith(LAYOUT_TAG)) {
        try { model.layout = JSON.parse(line.slice(LAYOUT_TAG.length)); }
        catch (e) { errors.push({ line: i + 1, msg: 'bad !studio layout line' }); }
        return;
      }
      if (line[0] === '!') return;         // comment
      if ((line[0] === '-' && line[1] !== '>') || line[0] === '/') {
        model.options.push(line); return;  // option: whole line
      }
      for (const t of line.split(/\s+/)) tokens.push({ t, line: i + 1 });
    });

    let state = null, group = null, i = 0;
    const isName = (t) => /^[A-Za-z0-9_$-]+$/.test(t) && t !== '->' && t !== '+';
    while (i < tokens.length) {
      const { t, line } = tokens[i];
      if (t.length > 1 && t.endsWith(':') && isName(t.slice(0, -1))) {
        state = { name: t.slice(0, -1), supers: [], events: [] };
        model.states.push(state); group = null; i++;
      } else if (t === ':' && state === null) {
        errors.push({ line, msg: "':' without a state name" }); i++;
      } else if (/^<[A-Za-z0-9_-]+>$/.test(t)) {
        if (!state) errors.push({ line, msg: 'superstate before any state' });
        else state.supers.push(t.slice(1, -1));
        i++;
      } else if (/^\([^)]*\)$/.test(t)) {
        if (!state) { errors.push({ line, msg: 'event before any state' }); i++; continue; }
        group = { names: [], next: '', modules: [], line };
        i++;
        while (i < tokens.length && isName(tokens[i].t)
               && !(tokens[i].t.endsWith(':'))) group.names.push(tokens[i++].t);
        if (i < tokens.length && tokens[i].t === '->') {
          i++;
          if (i < tokens.length && isName(tokens[i].t) && !tokens[i].t.endsWith(':')) {
            group.next = tokens[i++].t;
          }
        } else {
          errors.push({ line, msg: "event is missing '->'" });
        }
        if (!group.names.length) errors.push({ line, msg: 'event has no name' });
        for (const name of group.names) {
          state.events.push({ event: name, next: group.next, modules: group.modules });
        }
        group = { modules: group.modules, shared: true };
        // modules follow; they attach to the group's shared list
        const mods = group.modules;
        while (i < tokens.length && tokens[i].t === '+') {
          i++;
          if (i < tokens.length && isName(tokens[i].t)) mods.push(tokens[i++].t);
          else { errors.push({ line, msg: "'+' without a module name" }); break; }
        }
      } else {
        errors.push({ line, msg: "unexpected '" + t + "'" }); i++;
      }
    }
    // events from one group share a module array; give each its own copy
    for (const s of model.states) for (const e of s.events) e.modules = e.modules.slice();
    return { model, errors };
  }

  /* ---- writing ------------------------------------------------------- */

  function writeDialog(model) {
    const out = [];
    for (const o of model.options) out.push(o);
    const names = Object.keys(model.layout || {});
    if (names.length) out.push(LAYOUT_TAG + ' ' + JSON.stringify(model.layout));
    if (out.length) out.push('');
    for (const s of model.states) {
      out.push(s.name + ':');
      for (const sup of s.supers) out.push('    <' + sup + '>');
      for (const e of s.events) {
        out.push('    (--) ' + e.event.padEnd(20) + ' -> ' + e.next);
        for (const m of e.modules) out.push('          + ' + m);
      }
      out.push('');
    }
    return out.join('\n').replace(/[ \t]+$/gm, '') + '\n';
  }

  /* ---- flattening to the IR ------------------------------------------ */

  function moduleKind(name) {
    const flat = key(name).replace(/_/g, '');
    if (flat === 'dialogcall') return 'call';
    if (flat === 'dialogreturn') return 'return';
    if (flat === 'terminatetheprogram') return 'terminate';
    return null;
  }

  /*  Inherits superstate events (an event the state defines wins) and
   *  expands $other.  Returns {ir, errors}; ir mirrors lr -export=json but
   *  is keyed by names, with numbers following declaration order.         */
  function toIR(model) {
    const errors = [];
    const byKey = new Map();
    model.states.forEach((s, n) => {
      if (byKey.has(key(s.name))) errors.push('duplicate state ' + s.name);
      else byKey.set(key(s.name), n);
    });
    // resolve superstates depth-first, each state's events extended once
    const events = model.states.map((s) => s.events.map((e) => ({ ...e, modules: e.modules.slice() })));
    const done = new Set(), busy = new Set();
    const resolve = (n) => {
      if (done.has(n)) return;
      if (busy.has(n)) { errors.push('superstate loop at ' + model.states[n].name); return; }
      busy.add(n);
      for (const sup of model.states[n].supers) {
        const m = byKey.get(key(sup));
        if (m === undefined) { errors.push('superstate ' + sup + ' not found'); continue; }
        resolve(m);
        for (const se of events[m]) {
          if (events[n].some((e) => key(e.event) === key(se.event))) continue;
          events[n].push({
            event: se.event, next: se.next,
            modules: se.modules.map((x) => key(x) === key(model.states[m].name) ? model.states[n].name : x),
          });
        }
      }
      busy.delete(n); done.add(n);
    };
    model.states.forEach((_, n) => resolve(n));
    // $other: every event named anywhere that the state does not handle
    const allEvents = [];
    const seen = new Set();
    for (const list of events) for (const e of list) {
      if (key(e.event) !== '$other' && !seen.has(key(e.event))) { seen.add(key(e.event)); allEvents.push(e.event); }
    }
    events.forEach((list, n) => {
      const idx = list.findIndex((e) => key(e.event) === '$other');
      if (idx < 0) return;
      const tpl = list[idx];
      list.splice(idx, 1);
      for (const name of allEvents) {
        if (!list.some((e) => key(e.event) === key(name))) {
          list.push({ event: name, next: tpl.next, modules: tpl.modules.slice() });
        }
      }
    });

    const evNames = [], modNames = [];
    const evIdx = new Map(), modIdx = new Map();
    const num = (map, arr, name) => {
      if (!map.has(key(name))) { map.set(key(name), arr.length); arr.push(name); }
      return map.get(key(name));
    };
    const transitions = [];
    events.forEach((list, n) => {
      for (const e of list) {
        let next = n;
        if (e.next) {
          const m = byKey.get(key(e.next));
          if (m === undefined) errors.push('next state ' + e.next + ' not defined');
          else next = m;
        }
        transitions.push({
          state: n, event: num(evIdx, evNames, e.event), next,
          modules: e.modules.map((x) => num(modIdx, modNames, x)),
        });
      }
    });
    const dflt = byKey.get('defaults');
    return {
      ir: {
        libero_ir: 1,
        defaults_state: dflt === undefined ? null : dflt,
        states: model.states.map((s, n) => ({ number: n, name: s.name })),
        events: evNames.map((name, n) => ({ number: n, name })),
        modules: modNames.map((name, n) => ({ number: n, name })),
        transitions,
      },
      errors,
    };
  }

  /* ---- running -------------------------------------------------------- */

  const TERMINATE = -1;

  class Machine {
    constructor(ir) {
      this.ir = ir;
      this.table = new Map();
      for (const t of ir.transitions) this.table.set(t.state + ',' + t.event, t);
      this.defaults = ir.defaults_state;
      this.evByKey = new Map(ir.events.map((e) => [key(e.name), e.number]));
      this.ok = this.evByKey.get('ok');
      this.ret = this.evByKey.get('return');
    }
    eventNumber(name) { return this.evByKey.get(key(name)); }
    /*  The transition an event would use from `state`, or null.           */
    find(state, event) {
      let t = this.table.get(state + ',' + event);
      if (t) return t;
      if (this.defaults !== null) t = this.table.get(this.defaults + ',' + event);
      return t || null;
    }
    /*  Events the dialog accepts in this state.                           */
    accepted(state) {
      return this.ir.events.filter((e) => this.find(state, e.number)).map((e) => e.number);
    }
    /*  One interpreter iteration.  cfg = {state, stack}.  Returns
     *  {cfg, next, lines, transition, error}; next is a forced event, null
     *  when the program must ask for one, or TERMINATE.                    */
    step(cfg, event) {
      const ir = this.ir;
      let state = cfg.state;
      const stack = cfg.stack.slice();
      const savest = state;
      let t = this.table.get(state + ',' + event);
      if (!t && this.defaults !== null) {
        state = this.defaults;
        t = this.table.get(state + ',' + event);
      }
      if (!t) {
        return { cfg, next: null, lines: [], transition: null,
                 error: "event '" + ir.events[event].name + "' is not accepted in state '"
                        + ir.states[savest].name + "'" };
      }
      const lines = ['', ir.states[state].name + ':', '    (--) ' + ir.events[event].name + '-Event'];
      let raised = null, terminate = false, error = null;
      for (const m of t.modules) {
        if (raised !== null) break;
        const name = ir.modules[m].name;
        lines.push('          + ' + name);
        const kind = moduleKind(name);
        if (kind === 'call') stack.push(state);
        else if (kind === 'return') {
          if (!stack.length) { error = 'Dialog-Return with an empty stack'; break; }
          state = stack.pop();
          raised = this.ret === undefined ? null : this.ret;
          if (raised === null) { error = "Dialog-Return needs a 'Return' event in the dialog"; break; }
        } else if (kind === 'terminate') terminate = true;
      }
      let next = null;
      if (raised !== null) {
        next = raised;
        lines.push('    (=>) ' + ir.events[raised].name + '-Event');
      } else if (!error) state = t.next;
      if (terminate) next = TERMINATE;
      if (this.defaults !== null && state === this.defaults) state = savest;
      return { cfg: { state, stack }, next, lines, transition: t, error };
    }
    /*  Plays a whole run (as lrsim.py does) for tests: script is event numbers. */
    trace(script, init) {
      script = script.slice();
      let cfg = { state: 0, stack: [] };
      let next = init === undefined ? this.ok : init;
      const out = [];
      while (next !== TERMINATE) {
        const r = this.step(cfg, next);
        if (r.error) { out.push('ERROR: ' + r.error); break; }
        out.push(...r.lines);
        cfg = r.cfg;
        next = r.next;
        if (next === null) next = script.length ? script.shift() : TERMINATE;
      }
      return out;
    }
  }

  const api = { key, parseDialog, writeDialog, toIR, Machine, moduleKind, TERMINATE };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.LiberoCore = api;
})(typeof self !== 'undefined' ? self : this);
