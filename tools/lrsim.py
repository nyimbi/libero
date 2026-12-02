#!/usr/bin/env python3
"""Reference interpreter for Libero dialogs, built only from the exported IR.

    lr -export=json calc            # writes calc.json
    lrsim.py calc.json --trace 3,0,1
    lrsim.py calc.json --coverage

It reproduces the interpreter every schema generates, as an independent
oracle: modules do nothing except Terminate-The-Program (ends the dialog),
Dialog-Call and Dialog-Return; get_external_event feeds events from a
script and terminates when the script runs out.  `trace` returns what
-animate prints, so any generated program can be diffed against it.

Semantics (see lrschema.c, lrschema.pl):
  * the first state is state 0; initialise sets the next event to Ok;
  * if a state has no transition for the event, the defaults state is tried
    (and the state is restored afterwards if the transition ends there);
  * modules run in order until one raises an exception;
  * Dialog-Return restores the caller's state and raises Return;
  * an exception makes the exception event (or the current one) the next.
"""
import argparse
import json
import sys
from collections import deque

TERMINATE = -1
NULL_EVENT = -2


class Machine:
    def __init__(self, ir):
        self.ir = ir
        self.states = {s["number"]: s["name"] for s in ir["states"]}
        self.events = {e["number"]: e["name"] for e in ir["events"]}
        # animate prints event names the way $name does in :do event, with a
        # "-Event" suffix; the lookup table above keeps the plain IR names
        self.shown = {k: v + "-Event" for k, v in self.events.items()}
        self.modules = {m["number"]: m["name"] for m in ir["modules"]}
        self.defaults = ir["defaults_state"]
        self.table = {(t["state"], t["event"]): t for t in ir["transitions"]}
        by_name = {n.lower().replace("_", "-"): k for k, n in self.events.items()}
        self.ok = by_name.get("ok")
        self.ret = by_name.get("return")

    @staticmethod
    def _kind(name):
        flat = name.lower().replace("-", "").replace("_", "")
        if flat == "dialogcall":
            return "call"
        if flat == "dialogreturn":
            return "return"
        if flat == "terminatetheprogram":
            return "terminate"
        return None

    def step(self, cfg, event):
        """One interpreter iteration from cfg=(state, stack) on event.

        Returns (new_cfg, next_event_or_None, trace_lines, accepted)."""
        state, stack = cfg
        stack = list(stack)
        savest = state
        t = self.table.get((state, event))
        if t is None and self.defaults is not None:
            state = self.defaults
            t = self.table.get((state, event))
        if t is None:
            return cfg, None, [], False
        lines = ["", "%s:" % self.states[state],
                 "    (--) %s" % self.shown[event]]
        raised = None
        nxt = None
        terminate = False
        for m in t["modules"]:
            if raised is not None:
                break
            name = self.modules[m]
            lines.append("          + %s" % name)
            kind = self._kind(name)
            if kind == "call":
                stack.append(state)
            elif kind == "return":
                if not stack:
                    raise RuntimeError("Dialog-Return underflow")
                state = stack.pop()
                raised = self.ret
            elif kind == "terminate":
                terminate = True
        if raised is not None:
            nxt = raised
            lines.append("    (=>) %s" % self.shown[nxt])
        else:
            state = t["next"]
        if terminate:
            nxt = TERMINATE
        if self.defaults is not None and state == self.defaults:
            state = savest
        return (state, tuple(stack)), nxt, lines, True

    def trace(self, script, init=None):
        """-animate output for one run.

        `script` lists the events get_external_event supplies; `init` is the
        event initialise_the_program sets (default Ok)."""
        script = list(script)
        cfg = (0, ())
        out = []
        nxt = self.ok if init is None else init
        while nxt != TERMINATE:
            event = nxt
            cfg, after, lines, ok = self.step(cfg, event)
            if not ok:
                out.append("ERROR: state %d event %d not accepted" % (cfg[0], event))
                break
            out.extend(lines)
            nxt = after
            if nxt is None:
                nxt = script.pop(0) if script else TERMINATE
        return out

    def key(self, cfg, event):
        """Table entry an event would use in this configuration, or None."""
        if (cfg[0], event) in self.table:
            return (cfg[0], event)
        if self.defaults is not None and (self.defaults, event) in self.table:
            return (self.defaults, event)
        return None

    def settle(self, cfg, nxt, covered):
        """Run events modules supplied (Ok, Return) until one is needed from
        outside or the dialog ends.  Adds the transitions used to `covered`."""
        while nxt is not None and nxt != TERMINATE:
            k = self.key(cfg, nxt)
            if k is None:
                raise RuntimeError("event %s not accepted in state %s"
                                   % (self.events[nxt], self.states[cfg[0]]))
            covered.add(k)
            cfg, nxt, _, _ = self.step(cfg, nxt)
        return cfg, nxt

    def coverage(self, max_scripts=64):
        """Runs that between them take every reachable transition.

        Each run is {"init": event, "script": [events]}.  Greedy nearest-first
        search over (state, call stack) configurations; a run ends when the
        dialog terminates or nothing new is reachable.  Runs after the first
        start with an event the first state has not yet been seen to handle.
        Transitions no run reaches are unreachable."""
        todo = set(self.table)
        scripts = []
        events = sorted(self.events)
        while todo and len(scripts) < max_scripts:
            before = len(todo)
            covered = set()
            cand = sorted(e for e in self.events if e != self.ok
                          and self.key((0, ()), e) in todo)
            init = self.ok if (not scripts or not cand) else cand[0]
            cfg, nxt = self.settle((0, ()), init, covered)
            todo -= covered
            script = []
            while nxt is None:
                path = self._nearest(cfg, todo, events)
                if path is None:
                    break
                for ev in path:
                    covered = {self.key(cfg, ev)}
                    cfg, nxt, _, _ = self.step(cfg, ev)
                    script.append(ev)
                    cfg, nxt = self.settle(cfg, nxt, covered)
                    todo -= covered
                    if nxt == TERMINATE:
                        break
                if nxt == TERMINATE:
                    break
            if len(todo) == before:      # nothing new: the rest is unreachable
                break
            scripts.append({"init": init, "script": script})
        return scripts

    def _nearest(self, cfg, todo, events):
        """Shortest external-event list that uses an uncovered transition."""
        seen = {cfg}
        queue = deque([(cfg, [])])
        while queue:
            c, path = queue.popleft()
            for ev in events:
                k = self.key(c, ev)
                if k is None:
                    continue
                covered = {k}
                c2, nxt, _, _ = self.step(c, ev)
                try:
                    c2, nxt = self.settle(c2, nxt, covered)
                except RuntimeError:
                    continue
                if covered & todo:
                    return path + [ev]
                if nxt is None and c2 not in seen and len(c2[1]) <= 4:
                    seen.add(c2)
                    queue.append((c2, path + [ev]))
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("ir", help="IR file written by lr -export=json")
    ap.add_argument("--trace", help="comma-separated event numbers fed to get_external_event")
    ap.add_argument("--init", type=int, help="event number initialise sets (default Ok)")
    ap.add_argument("--coverage", action="store_true",
                    help="print scripts covering every transition, as JSON")
    args = ap.parse_args(argv)
    m = Machine(json.load(open(args.ir)))
    if args.coverage:
        print(json.dumps(m.coverage()))
    else:
        script = [int(x) for x in (args.trace or "").split(",") if x]
        print("\n".join(m.trace(script, args.init)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
