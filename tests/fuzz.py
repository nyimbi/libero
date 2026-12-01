#!/usr/bin/env python3
"""Mutation fuzzer for lr.  Usage: fuzz.py LR_BINARY [iterations] [seed]

Mutates dialogs (and, every fourth run, the schema) and runs the binary.
Build it with `make SAN=1` first: a pass means no sanitizer report, no
signal, no hang and no 'segment error' message.  Crashing inputs are kept
in tests/crashes/.  Deterministic for a given seed.
"""
import os, random, shutil, subprocess, sys, tempfile

lr = os.path.abspath(sys.argv[1])
iters = int(sys.argv[2]) if len(sys.argv) > 2 else 500
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, "..", "src")
crashes = os.path.join(here, "crashes")
rng = random.Random(seed)

dialogs = sorted(f for f in os.listdir(src) if f.endswith(".l") and f.startswith("lr"))
schemas = ["lrschema.c", "lrschema.cob", "lrschema.sql", "lrschema.php"]
interesting = [b":", b"$", b"\n", b"\t", b"(", b")", b"-", b"!", b"<", b"=", b"\\", b'"',
               b"'", b"\x00", b"\xff", b"A" * 3000, b"%s%n", b"-1", b"99999999999"]

def mutate(data: bytes) -> bytes:
    d = bytearray(data)
    for _ in range(rng.randint(1, 6)):
        if not d:
            d = bytearray(b"x")
        i = rng.randrange(len(d))
        op = rng.randrange(6)
        if op == 0:
            d[i] = rng.randrange(256)
        elif op == 1:
            d[i:i] = rng.choice(interesting)
        elif op == 2:
            del d[i:i + rng.randint(1, 40)]
        elif op == 3:
            j = rng.randrange(len(d))
            d[i:i] = d[j:j + rng.randint(1, 200)]
        elif op == 4:
            lines = bytes(d).split(b"\n")
            rng.shuffle(lines)
            d = bytearray(b"\n".join(lines))
        else:
            d[i:i + 1] = b""
    return bytes(d)

bad = 0
os.makedirs(crashes, exist_ok=True)
for n in range(iters):
    work = tempfile.mkdtemp(prefix="libero-fuzz.")
    try:
        name = rng.choice(dialogs)
        schema = "lrschema.c"
        for f in os.listdir(src):
            if f == "lrmesg.txt" or f.startswith("lrschema."):
                shutil.copy(os.path.join(src, f), work)
        dlg = open(os.path.join(src, name), "rb").read()
        if n % 4 == 3:
            schema = rng.choice(schemas)
            sp = os.path.join(work, schema)
            open(sp, "wb").write(mutate(open(sp, "rb").read()))
        else:
            dlg = mutate(dlg)
        open(os.path.join(work, "t.l"), "wb").write(dlg)
        try:
            p = subprocess.run([lr, "-path=" + work, "-schema=" + schema,
                                "-source=t", "-opt:model=procedure", "t"],
                               cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
            out = p.stdout + p.stderr
            why = None
            if p.returncode < 0 or p.returncode in (134, 139):
                why = "signal/abort rc=%d" % p.returncode
            elif b"Sanitizer" in out or b"runtime error" in out:
                why = "sanitizer"
            elif b"SEGMENT" in out.upper() and b"ERROR" in out.upper():
                why = "segment error"
        except subprocess.TimeoutExpired:
            why, out = "hang", b""
        if why:
            bad += 1
            tag = "%d-%d-%s" % (seed, n, schema)
            shutil.copy(os.path.join(work, "t.l"), os.path.join(crashes, tag + ".l"))
            if schema != "lrschema.c":
                shutil.copy(os.path.join(work, schema), os.path.join(crashes, tag + "." + schema))
            first = [l for l in out.decode("latin-1").splitlines() if "ERROR" in l or "SUMMARY" in l or "runtime" in l]
            print("CRASH", tag, why, first[:1])
    finally:
        shutil.rmtree(work, ignore_errors=True)
print("%d iterations, %d bad" % (iters, bad))
sys.exit(1 if bad else 0)
