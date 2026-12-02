"""Runs one event of a stored dialog instance.

A Libero interpreter is a loop that keeps its state in module globals and asks
the program for the next event when no module has raised one. Here an instance
lives in a database row instead: `step` loads its state number, feeds one
event, lets the interpreter run until it would ask for more input, and returns
the new state number. The interpreter is the generated one, unchanged.

The generated module holds its state in globals, so steps of one dialog run
one at a time (a lock). Steps do no I/O, so the lock is held for microseconds.
"""
import threading


class Rejected(Exception):
    """A module refuses the request: nothing is changed, the caller gets `status`."""

    def __init__(self, status, code, message=""):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


class NotAllowed(Exception):
    def __init__(self, state, event, allowed):
        super().__init__("%s not allowed in %s" % (event, state))
        self.state, self.event, self.allowed = state, event, allowed


class Stop(Exception):
    """Raised by the program's get_external_event: the step is complete."""


def event_attr(name):
    return name.lower().replace("-", "_") + "_event"


def emit(fsm, ctx, name):
    """Raise an event from a module, and note it in the step's chain."""
    fsm.the_next_event = getattr(fsm, event_attr(name))
    ctx.chain.append(name.lower().replace("-", "_"))


class Dialog:
    def __init__(self, fsm, program):
        self.fsm, self.program = fsm, program
        self.lock = threading.Lock()
        v = vars(fsm)
        self.state_name = {n: k[len("LR_STATE_"):] for k, n in v.items() if k.startswith("LR_STATE_")}
        self.state_number = {name: n for n, name in self.state_name.items()}
        self.event_number = {k[:-len("_event")]: n for k, n in v.items()
                             if k.endswith("_event") and isinstance(n, int) and n >= 0}

    def allowed(self, state, among=None):
        """Event names the dialog accepts in `state` (the generated table, not a copy of it)."""
        names = [e for e, n in self.event_number.items() if self.fsm.LR_action[state][n]]
        return sorted(e for e in names if among is None or e in among)

    def step(self, state, event, ctx):
        n = self.event_number[event]
        if not self.fsm.LR_action[state][n]:
            raise NotAllowed(self.state_name[state], event, self.allowed(state))
        p = self.program
        with self.lock:
            p.ctx, p._start, ctx.chain = ctx, (state, n), [event]
            try:
                self.fsm.run(vars(p))
            except Stop:
                pass
            finally:
                p.ctx = None
            return self.fsm.LR_state, ctx.chain
