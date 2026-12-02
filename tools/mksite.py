#!/usr/bin/env python3
"""Builds the Libero website (website/*.htm, website/doc/news*.html) from the
Markdown in website/src and the plain-text newsletters in website/doc.

    python3 tools/mksite.py            # write the site
    python3 tools/mksite.py --check    # exit 1 if the committed output is stale

Needs pandoc (3.x) for Markdown to HTML. Page names stay the same as the 1997
site, so old links keep working; the original pages are in website/legacy.
"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "website"
SRC = ROOT / "src"
DOC = ROOT / "doc"
SITE_NAV = [("Home", "index.htm"), ("Download", "index1.htm"), ("Documentation", "lrdoc.htm"),
            ("Newsletters", "news.htm"), ("Changes", "index3.htm")]
FAMILIES = {"index": "Libero home", "lrintr": "Introduction", "lrlang": "Languages",
            "lrtech": "Technical reference", "lruser": "User guide", "lrinst": "Installation"}
CSS_NAME = "style.css"


def esc(s):
    return html.escape(s, quote=True)


def front_matter(text):
    m = re.match(r"---\n(.*?)\n---\n\n?", text, re.S)
    meta = {}
    for line in m.group(1).splitlines():
        k, v = line.split(": ", 1)
        meta[k] = json.loads(v)
    return meta, text[m.end():]


def md_to_html(md):
    return subprocess.run(["pandoc", "-f", "markdown-smart", "-t", "html5", "--wrap=none", "--no-highlight"],
                          input=md, capture_output=True, text=True, check=True).stdout


def layout(title, body, *, prefix="", page="", family_nav="", footer_extra="", description="", prevnext=""):
    nav = "".join('<a href="%s%s"%s>%s</a>' % (prefix, href, ' aria-current="page"' if href == page else "", label)
                  for label, href in SITE_NAV)
    desc = '<meta name="description" content="%s">\n' % esc(description) if description else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} - Libero</title>
{desc}<link rel="stylesheet" href="{prefix}{CSS_NAME}">
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site">
<a class="brand" href="{prefix}index.htm"><img src="{prefix}lr_tiny.gif" alt="" width="28" height="30"><span>Libero</span></a>
<nav aria-label="Site">{nav}</nav>
</header>
<div class="wrap{' has-side' if family_nav else ''}">
{family_nav}<main id="main">
{body}{prevnext}</main>
</div>
<footer class="site">
<p>Libero is a finite state machine code generator by iMatix. Archived site, copyright &copy; 1996-1999 iMatix.
Current source and releases: <a href="https://github.com/nyimbi/libero">github.com/nyimbi/libero</a>.</p>{footer_extra}
</footer>
</body>
</html>
"""


# ---- Markdown pages --------------------------------------------------------

def family_of(name):
    m = re.fullmatch(r"(index|lrintr|lrlang|lrtech|lruser|lrinst)(\d*)", name)
    return (m.group(1), int(m.group(2) or 0)) if m else (None, 0)


def demote_extra_h1(md):
    """lrdoc.htm and lrlang.htm hold several parts, each opening with an h1.
    Keep the first h1 and push every heading after the second h1 down a level."""
    lines = md.split("\n")
    tops = [i for i, l in enumerate(lines) if l.startswith("# ")]
    if len(tops) <= 1:
        return md
    for i in range(tops[1], len(lines)):
        if re.match(r"#{1,5} ", lines[i]):
            lines[i] = "#" + lines[i]
    return "\n".join(lines)


def build_pages(out):
    pages = {}
    for p in sorted(SRC.glob("*.md")):
        meta, body = front_matter(p.read_text(encoding="utf-8"))
        pages[p.stem] = (meta, body)
    fam = {}
    for name in pages:
        f, n = family_of(name)
        if f:
            fam.setdefault(f, []).append((n, name))
    for name, (meta, body) in pages.items():
        f, _ = family_of(name)
        side = ""
        if f:
            items = "".join('<li><a href="%s.htm"%s>%s</a></li>' % (
                n, ' aria-current="page"' if n == name else "", esc(pages[n][0]["title"]))
                for _, n in sorted(fam[f]))
            side = '<aside class="side"><nav aria-label="%s"><h2>%s</h2><ol>%s</ol></nav></aside>\n' % (
                FAMILIES[f], FAMILIES[f], items)
        links = []
        for key, label in (("prev", "Previous"), ("next", "Next")):
            if key in meta:
                t = pages.get(meta[key][:-4], ({"title": meta[key]},))[0]["title"]
                links.append('<a rel="%s" href="%s"><span>%s</span> %s</a>' % (key, meta[key], label, esc(t)))
        pn = '<nav class="prevnext" aria-label="Page">%s</nav>\n' % "".join(links) if links else ""
        rev = meta.get("revised")
        extra = '\n<p class="rev">Page revised %s.</p>' % esc(rev) if rev else ""
        body = demote_extra_h1(body)
        # The old pages open with a heading that repeats the title: make it the h1.
        m = re.search(r"^(#{1,3}) (.*)$", body, re.M)
        plain = lambda t: re.sub(r"\s+", " ", re.sub(r"\[(.*?)\]\{[^}]*\}", r"\1", t).replace("\\", "")).strip().lower()
        if m and plain(m.group(2)) == plain(meta["title"]) and not body[:m.start()].strip().replace("[ ]{", "").strip("}#\n ").count(" "):
            body = body[:m.start()] + "# " + m.group(2) + body[m.end():]
            content = md_to_html(body)
        else:
            content = "<h1>%s</h1>\n%s" % (esc(meta["title"]), md_to_html(body))
        out[name + ".htm"] = layout(meta["title"], content, page=name + ".htm", family_nav=side,
                                    footer_extra=extra, prevnext=pn)


# ---- newsletters -----------------------------------------------------------

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
SECTION = re.compile(r"^ ?== ([A-Z][A-Z \-/&']*?) ?[-.]{5,}.*$")
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5}


def read_text(path):
    raw = path.read_bytes()
    try:
        t = raw.decode("utf-8")
    except UnicodeDecodeError:
        t = raw.decode("cp1252", errors="replace")
    return t.replace("\r\n", "\n").replace("\r", "\n").expandtabs(8)


def paragraphs(lines):
    """Blocks of lines -> HTML. Flush-left prose is reflowed; anything indented,
    aligned in columns or list-like is kept as preformatted text."""
    out, block = [], []

    def flush():
        if not block:
            return
        base = min(len(l) - len(l.lstrip()) for l in block)
        rows = [l[base:].rstrip() for l in block]
        prose = (all(not r.startswith(" ") for r in rows)
                 and not any(re.search(r"\S {3,}\S", r) for r in rows)
                 and not any(re.match(r"([-*o+>|]|\d+[.)])\s", r) for r in rows))
        body = rows[:-1] or rows
        if prose and len(rows) > 1 and sum(len(r) for r in body) / len(body) < 50:
            # short lines are verse, an address or a signature: keep the breaks
            out.append("<p>%s</p>" % "<br>\n".join(esc(r.strip()) for r in rows))
        elif prose:
            out.append("<p>%s</p>" % esc(" ".join(r.strip() for r in rows)))
        else:
            out.append("<pre>%s</pre>" % esc("\n".join(rows)))
        block.clear()

    for l in lines:
        if l.strip():
            block.append(l)
        else:
            flush()
    flush()
    return "\n".join(out)


def parse_news(path):
    name = path.stem
    yy, mm = int(name[4:6]), int(name[6:8])
    year = (1900 + yy)
    text = read_text(path)
    lines = text.split("\n")
    vol = re.search(r"Volume ([IVX]+) Issue (\d+)", text) or re.search(r"Liberetto Vol ([IVX]+)/(\d+)", text)
    title = "iMatix Newsletter, %s %d" % (MONTHS[mm - 1], year)
    sections, head, cur = [], [], None
    for l in lines:
        m = SECTION.match(l)
        if m:
            cur = [m.group(1).title().replace("The Program", "the Program"), []]
            sections.append(cur)
        elif cur is None:
            head.append(l)
        else:
            cur[1].append(l)
    return {"name": name, "year": year, "month": mm, "title": title, "head": head, "sections": sections,
            "issue": ("Volume %s, issue %s" % vol.groups()) if vol else ""}


def build_news(out):
    items = [parse_news(p) for p in sorted(DOC.glob("news*.txt"))]
    for i, n in enumerate(items):
        parts = ["<h1>%s</h1>" % esc(n["title"])]
        meta = [n["issue"]] if n["issue"] else []
        meta.append('<a href="%s.txt">plain text original</a>' % n["name"])
        parts.append('<p class="meta">%s</p>' % " &middot; ".join(meta))
        head = [l for l in n["head"] if l.strip()]
        if head:
            parts.append('<details class="orig"><summary>Original header</summary><pre>%s</pre></details>'
                         % esc("\n".join(n["head"]).strip("\n")))
        for title, body in n["sections"]:
            if title.upper().startswith("TERMINATE"):
                continue
            parts.append("<h2>%s</h2>\n%s" % (esc(title), paragraphs(body)))
        links = []
        if i:
            links.append('<a rel="prev" href="%s.html"><span>Previous</span> %s</a>' % (items[i - 1]["name"], esc(items[i - 1]["title"])))
        if i + 1 < len(items):
            links.append('<a rel="next" href="%s.html"><span>Next</span> %s</a>' % (items[i + 1]["name"], esc(items[i + 1]["title"])))
        out["doc/%s.html" % n["name"]] = layout(
            n["title"], "\n".join(parts), prefix="../", page="news.htm",
            prevnext='<nav class="prevnext" aria-label="Issue">%s</nav>\n' % "".join(links))
    years = {}
    for n in items:
        years.setdefault(n["year"], []).append(n)
    body = ["<h1>Newsletters</h1>",
            "<p>%d issues of the iMatix newsletter (first called <em>Liberetto</em>), January 1996 to December 1999. "
            "Each is also available as the plain text it was sent as.</p>" % len(items)]
    for y in sorted(years):
        body.append("<h2>%d</h2>\n<ul class=\"issues\">" % y)
        for n in years[y]:
            body.append('<li><a href="doc/%s.html">%s %d</a>%s <a class="txt" href="doc/%s.txt">txt</a></li>' % (
                n["name"], MONTHS[n["month"] - 1], y, (" <span>%s</span>" % esc(n["issue"])) if n["issue"] else "", n["name"]))
        body.append("</ul>")
    out["news.htm"] = layout("Newsletters", "\n".join(body), page="news.htm")


def build_all():
    out = {}
    build_pages(out)
    build_news(out)
    out[CSS_NAME] = (Path(__file__).parent / "site.css").read_text()
    return out


def main():
    out = build_all()
    if "--check" in sys.argv:
        stale = [k for k, v in out.items() if not (ROOT / k).exists() or (ROOT / k).read_text(encoding="utf-8") != v]
        print("stale: %s" % ", ".join(stale) if stale else "site is up to date")
        sys.exit(1 if stale else 0)
    for k, v in out.items():
        (ROOT / k).write_text(v, encoding="utf-8")
    print("wrote %d files" % len(out))


if __name__ == "__main__":
    main()
