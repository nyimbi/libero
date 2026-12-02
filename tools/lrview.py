#!/usr/bin/env python3
"""Build one self-contained HTML page for a Libero dialog.

    lrview.py [--lr PATH] [--source prog.c] dialog.l [-o out.html]

The page has three parts:
  * a state diagram (Graphviz `dot` renders it; every state links to its
    place in the dialog listing),
  * the dialog listing from Framer (tools/framer, the iMatix companion tool),
    where every next state and module is a link,
  * with --source, the program source from Framer, where each module banner
    is a link target.

Without `dot` the diagram is left out, with a note on the page.  Without
--source, module names are plain text.  Needs perl for Framer.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMER_DIR = os.path.join(HERE, "framer")


def anchor(name):
    """Framer's anchor for a name: lowercase letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def dot_text(ir):
    """DOT for the exported IR.  Nodes link to the dialog listing anchors."""
    q = lambda s: '"%s"' % s.replace("\\", "\\\\").replace('"', '\\"')
    states = {s["number"]: s["name"] for s in ir["states"]}
    events = {e["number"]: e["name"] for e in ir["events"]}
    modules = {m["number"]: m["name"] for m in ir["modules"]}
    out = ["digraph dialog {", "  rankdir=LR;",
           "  node [shape=box, style=rounded, fontname=Helvetica];",
           "  edge [fontname=Helvetica, fontsize=10];"]
    for n, name in states.items():
        extra = ", style=\"rounded,dashed\"" if n == ir["defaults_state"] else ""
        out.append("  %s [URL=%s, tooltip=%s%s];" % (
            q(name), q("#" + anchor(name)), q(name), extra))
    if states:
        out.append("  start [shape=point]; start -> %s;" % q(states[0]))
    for t in ir["transitions"]:
        label = events[t["event"]]
        if t["modules"]:
            label += "\\n" + "\\n".join("+ " + modules[m] for m in t["modules"])
        dashed = ", style=dashed" if t["state"] == ir["defaults_state"] else ""
        out.append("  %s -> %s [label=%s%s];" % (
            q(states[t["state"]]), q(states[t["next"]]), q(label), dashed))
    out.append("}")
    return "\n".join(out) + "\n"


def run(cmd, cwd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)


def framer_pages(work, dialog_base, source_name):
    """Run Framer; return (dialog_body, source_body) HTML fragments."""
    p = run(["perl", "-I" + FRAMER_DIR, os.path.join(FRAMER_DIR, "framer"),
             source_name, dialog_base + ".l"], work)
    stem = os.path.splitext(source_name)[0]
    stem = stem[:8] if len(stem) > 8 else stem
    found = {}
    for f in os.listdir(work):
        if f.endswith(".htm"):
            found[f] = open(os.path.join(work, f), encoding="utf-8",
                            errors="replace").read()
    dpage = next((v for k, v in found.items() if k.endswith("d.htm")), None)
    spage = next((v for k, v in found.items() if k.endswith("s.htm")), None)
    if dpage is None or spage is None:
        raise RuntimeError("framer produced no pages: " + p.stdout + p.stderr)
    return body_of(dpage), body_of(spage)


def body_of(page):
    m = re.search(r"<PRE>(.*?)</PRE>", page, re.S | re.I)
    return m.group(1) if m else ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("dialog")
    ap.add_argument("--lr", default=os.path.join(HERE, "..", "src", "lr"))
    ap.add_argument("--source", help="program source to show beside the dialog")
    ap.add_argument("-o", "--output")
    args = ap.parse_args(argv)

    lr = os.path.abspath(args.lr)
    dialog = os.path.abspath(args.dialog)
    base = os.path.splitext(os.path.basename(dialog))[0]
    out_path = args.output or base + ".html"
    work = tempfile.mkdtemp(prefix="lrview.")
    try:
        shutil.copy(dialog, os.path.join(work, base + ".l"))
        p = run([lr, "-path=" + os.path.dirname(lr), "-export=json", base], work)
        if p.returncode:
            sys.exit("lr failed:\n" + p.stdout + p.stderr)
        ir = json.load(open(os.path.join(work, base + ".json")))

        if args.source:
            src_name = os.path.basename(args.source)
            shutil.copy(args.source, os.path.join(work, src_name))
        else:
            src_name = base + ".src"
            open(os.path.join(work, src_name), "w").close()
        dbody, sbody = framer_pages(work, base, src_name)

        # one page: no frames, so module links point inside the page
        dbody = re.sub(r'HREF="[^"#]*s\.htm#([^"]*)"\s+TARGET="source"',
                       r'HREF="#src-\1"', dbody, flags=re.I)
        sbody = re.sub(r'NAME="([^"]*)"', r'id="src-\1"', sbody, flags=re.I)
        dbody = re.sub(r'<A NAME="([^"]*)">', r'<a id="\1">', dbody, flags=re.I)
        # a module link needs a banner in the source; drop the rest
        have = set(re.findall(r'id="(src-[^"]*)"', sbody)) if args.source else set()
        dbody = re.sub(r'<A HREF="#(src-[^"]*)">(.*?)</A>',
                       lambda m: m.group(0) if m.group(1) in have else m.group(2),
                       dbody, flags=re.I)

        svg = ""
        if shutil.which("dot"):
            d = subprocess.run(["dot", "-Tsvg"], input=dot_text(ir),
                               capture_output=True, text=True)
            if d.returncode == 0:
                svg = d.stdout[d.stdout.index("<svg"):]
        if not svg:
            svg = "<p><em>Install Graphviz (dot) to draw the diagram.</em></p>"

        title = html.escape(os.path.basename(dialog))
        page = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>%s</title>
<style>
body{font-family:system-ui,sans-serif;margin:1.5rem auto;max-width:72rem;padding:0 1rem;color:#1a1a1a}
pre{background:#f6f6f6;padding:1rem;overflow:auto;font-size:.85rem;border-radius:4px}
.diagram{overflow:auto;border:1px solid #ddd;border-radius:4px;padding:.5rem}
a{color:#0b5cad} :target{background:#fff3b0}
</style></head><body>
<h1>%s</h1>
<p>%d states, %d events, %d modules. Click a state in the diagram to jump to it.</p>
<div class="diagram">%s</div>
<h2>Dialog</h2><pre>%s</pre>
%s
<p><small>Listing by Framer 1.1 (iMatix), diagram by Graphviz.</small></p>
</body></html>
""" % (title, title, len(ir["states"]), len(ir["events"]), len(ir["modules"]),
            svg, dbody,
            ("<h2>Source</h2><pre>%s</pre>" % sbody) if args.source else "")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(page)
        print("wrote " + out_path)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
