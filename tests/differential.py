#!/usr/bin/env python3
"""Differential test: every target must behave exactly like the reference.

Usage: differential.py LR_BINARY [--examples] [target ...]

--examples adds every dialog in examples/dialogs to the test dialogs.

For each dialog the harness exports the IR (lr -export=json), asks the
reference interpreter (tools/lrsim.py) for runs that cover every transition,
and then, for every target in targets.json: generates code with -animate and
a template that feeds the run's events, builds it, runs each run, and
compares the -animate trace with the reference trace line by line.  A target
whose toolchain is missing is skipped.
"""
import json, os, re, shutil, subprocess, sys, tempfile

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "tools"))
import lrsim  # noqa: E402

lr = os.path.abspath(sys.argv[1])
args = sys.argv[2:]
with_examples = "--examples" in args
want_targets = [a for a in args if a != "--examples"]
src = os.path.abspath(os.path.join(here, "..", "src"))
manifest = json.load(open(os.path.join(here, "targets.json")))
DIALOGS = {"turnstile": os.path.join(here, "dialogs", "turnstile.l"),
           "subcall": os.path.join(here, "dialogs", "subcall.l"),
           "lrcalcd": os.path.join(src, "lrcalcd.l")}
if with_examples:
    import glob
    for ex in sorted(glob.glob(os.path.join(here, "..", "examples", "dialogs", "*.l"))):
        DIALOGS[os.path.splitext(os.path.basename(ex))[0]] = os.path.abspath(ex)
fail = 0


def check(name, ok, detail=""):
    global fail
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "\n" + detail[-600:]))
    fail |= not ok


def sh(cmd, cwd, env=None, timeout=300):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL, timeout=timeout)


def norm(text):
    lines = [l.rstrip() for l in text.splitlines()]
    while lines and lines[0] == "":
        lines.pop(0)
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def first_diff(want, got):
    for i in range(max(len(want), len(got))):
        w = want[i] if i < len(want) else "<end>"
        g = got[i] if i < len(got) else "<end>"
        if w != g:
            return "line %d: want %r got %r" % (i + 1, w, g)
    return ""


for name, path in DIALOGS.items():
    ir_dir = tempfile.mkdtemp(prefix="libero-ir.")
    try:
        shutil.copy(path, os.path.join(ir_dir, name + ".l"))
        p = sh([lr, "-path=" + src, "-export=json", name], ir_dir)
        if p.returncode:
            check("diff-%s-ir" % name, False, p.stdout + p.stderr)
            continue
        machine = lrsim.Machine(json.load(open(os.path.join(ir_dir, name + ".json"))))
        runs = machine.coverage()
        expect = [norm("\n".join(machine.trace(r["script"], r["init"]))) for r in runs]
        check("diff-%s-reference (%d runs)" % (name, len(runs)),
              runs and all("ERROR" not in " ".join(e) for e in expect))
        covered = set()
        for r in runs:
            cfg, nxt, sc = (0, ()), r["init"], list(r["script"])
            while nxt != lrsim.TERMINATE:
                covered.add(machine.key(cfg, nxt))
                cfg, after, _, _ = machine.step(cfg, nxt)
                nxt = after if after is not None else (sc.pop(0) if sc else lrsim.TERMINATE)
        missing = [(machine.states[a], machine.events[b]) for (a, b) in sorted(set(machine.table) - covered)]
        check("diff-%s-every-transition-reachable" % name, not missing, "unreachable: %s" % missing)
    finally:
        shutil.rmtree(ir_dir, ignore_errors=True)

    for tname, t in manifest.items():
        if want_targets and tname not in want_targets:
            continue
        if not all(shutil.which(x) for x in t["needs"]):
            print("skip %s (needs %s)" % (tname, " ".join(t["needs"])))
            continue
        work = tempfile.mkdtemp(prefix="libero-diff.")
        try:
            mod = re.sub(r"\W", "_", name)     # generated sources need a valid identifier
            shutil.copy(path, os.path.join(work, mod + ".l"))
            tpl = "lr_template.tpl"      # a relative name: absolute paths are not found
            shutil.copy(os.path.join(here, "templates", t["template"]),
                        os.path.join(work, tpl))
            g = sh([lr, "-path=" + src, "-schema=" + t["schema"], "-animate",
                    "-source=" + mod, "-opt:template=" + tpl, mod], work)
            tag = "diff-%s-%s" % (tname, name)
            if g.returncode:
                check(tag, False, "generate: " + g.stdout + g.stderr)
                continue
            fmt = lambda a: [x.format(name=mod, src=src) for x in a]
            built = True
            for cmd in t["build"]:
                b = sh(fmt(cmd), work)
                if b.returncode:
                    check(tag, False, "build: " + b.stdout + b.stderr)
                    built = False
                    break
            if not built:
                continue
            bad = None
            for i, r in enumerate(runs):
                env = dict(os.environ, LR_INIT=str(r["init"]),
                           LR_SCRIPT=",".join(map(str, r["script"])))
                p = sh(fmt(t["run"]), work, env=env, timeout=60)
                got = norm(p.stdout)
                if got != expect[i] or p.returncode:
                    bad = "run %d (init=%d script=%s) rc=%d: %s %s" % (
                        i, r["init"], r["script"], p.returncode,
                        first_diff(expect[i], got), p.stderr[-200:])
                    break
            check("%s (%d runs)" % (tag, len(runs)), bad is None, bad or "")
        finally:
            shutil.rmtree(work, ignore_errors=True)
sys.exit(1 if fail else 0)
