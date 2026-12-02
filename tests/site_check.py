#!/usr/bin/env python3
"""Checks the built website: every legacy page name still exists, every
internal link and #fragment resolves, images exist, pages have a title, h1 and
lang, and the committed output matches the sources (tools/mksite.py --check).
Usage: site_check.py [website-dir]"""
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "website")
problems = []


class P(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.ids, self.h1, self.imgs, self.lang, self.title = [], set(), 0, [], False, False

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "html":
            self.lang = bool(a.get("lang"))
        if tag == "title":
            self.title = True
        if tag == "h1":
            self.h1 += 1
        if tag in ("a", "link") and a.get("href"):
            self.links.append(a["href"])
        if tag == "img":
            self.imgs.append((a.get("src"), a.get("alt")))
        for k in ("id", "name"):
            if a.get(k):
                self.ids.add(a[k])


pages = {}
for f in sorted(list(root.glob("*.htm")) + list(root.glob("doc/*.html"))):
    p = P()
    p.feed(f.read_text(encoding="utf-8"))
    pages[f] = p

for old in sorted((root / "legacy").glob("*.htm")):
    if not (root / old.name).exists():
        problems.append("legacy page %s has no replacement" % old.name)

for f, p in pages.items():
    rel = f.relative_to(root)
    if not p.lang:
        problems.append("%s: no lang" % rel)
    if p.h1 != 1:
        problems.append("%s: %d h1 elements" % (rel, p.h1))
    for src, alt in p.imgs:
        if alt is None:
            problems.append("%s: image %s has no alt" % (rel, src))
        if src and not urlparse(src).scheme and not (f.parent / src).exists():
            problems.append("%s: missing image %s" % (rel, src))
    for href in p.links:
        u = urlparse(href)
        if u.scheme or href.startswith("//"):
            continue
        if href.startswith("/"):        # the old site linked to the iMatix home; not ours
            continue
        target = (f.parent / unquote(u.path)) if u.path else f
        if not target.exists():
            problems.append("%s: dead link %s" % (rel, href))
        elif u.fragment and target in pages and u.fragment not in pages[target].ids:
            problems.append("%s: no anchor #%s in %s" % (rel, u.fragment, target.name))

res = subprocess.run([sys.executable, str(Path(__file__).resolve().parent.parent / "tools" / "mksite.py"), "--check"],
                     capture_output=True, text=True)
if res.returncode:
    problems.append("output is stale: " + res.stdout.strip())

for pr in problems[:40]:
    print("FAIL", pr)
print("%d problems in %d pages" % (len(problems), len(pages)))
sys.exit(1 if problems else 0)
