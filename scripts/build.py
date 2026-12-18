#!/usr/bin/env python3
"""Build the Panta-Rhei wiki from the game repository files.

Usage: python scripts/build.py <game-repo-dir> <output-dir>
"""
import html
import re
import shutil
import sys
from pathlib import Path

import yaml

GAME = Path(sys.argv[1] if len(sys.argv) > 1 else "_game")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "site")
RES = GAME / "Resources"


def load_locale():
    strings = {}
    paths = sorted((RES / "Locale").rglob("*.ftl"), key=lambda p: (0 if "en-US" in p.parts else 1, str(p)))
    for p in paths:
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                strings.setdefault(k.strip(), re.sub(r"\[[^]]*\]", "", v).strip())
    return strings


def load_entries():
    entries = {}
    for p in sorted((RES / "Prototypes/Guidebook").rglob("*.yml")):
        for d in yaml.safe_load(p.read_text(encoding="utf-8", errors="ignore")) or []:
            if isinstance(d, dict) and d.get("type") == "guideEntry" and "id" in d:
                entries[d["id"]] = d
    return entries


def title(entry, loc):
    key = entry.get("name") or entry["id"]
    return loc.get(key, entry["id"])


def copy_img(src, images):
    c = src.split("#", 1)[0].lstrip("/")
    for cand in (c, c + ".png", c + ".rsi"):
        f = RES / "Textures" / cand
        if f.is_file():
            rel = "assets/textures/" + cand
            (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, OUT / rel)
            images.add(rel)
            return rel
    return None


def xml_to_html(raw, images):
    t = "\n".join(l for l in raw.splitlines() if not l.lstrip().startswith("#") or l.lstrip().startswith("# ") or l.lstrip().startswith("## "))
    t = re.sub(r"(?m)^(#{1,6})[ ]+(.+)$", lambda m: "[head=%d]%s[/head]" % (min(len(m.group(1)), 5), m.group(2).strip()), t)
    t = re.sub(r'<icon[ ]+src="([^"]+)"[ ]*/>', r'[icon src="\1"/]', t)
    t = re.sub(r'<GuideEntityEmbed[ ]+Entity="([^"]+)"[ ]*/>', r'[[ENT:\1]]', t)
    t = re.sub(r'</?[A-Za-z][^>]*>', "", t)

    def img(m):
        r = copy_img(m.group(1), images)
        return "[[IMG:%s]]" % r if r else ""

    t = re.sub(r'\[icon[ ]+src="([^"]+)"[ ]*/?\]', img, t)

    def link(m):
        label = m.group(1) or m.group(2)
        return "[[LINK:%s:%s]]" % (m.group(3), label)

    t = re.sub(r'\[textlink=(?:"([^"]*)"|([^] ]+))[ ]+link="([^"]+)"[ ]*/?\]', link, t)
    t = html.escape(t, quote=False)
    t = t.replace("[bold]", "<b>").replace("[/bold]", "</b>")
    t = t.replace("[italic]", "<i>").replace("[/italic]", "</i>")
    t = re.sub(r"\[color=([^] ]+)\]", lambda m: '<span style="color:%s">' % m.group(1), t)
    t = t.replace("[/color]", "</span>")
    t = re.sub(r'\[keybind="([^"]+)"[ ]*/?\]', lambda m: "<kbd>%s</kbd>" % m.group(1), t)
    t = re.sub(r"\[head=([0-9])\](.*?)\[/head\]", lambda m: "<h%d>%s</h%d>" % (int(m.group(1)) + 1, m.group(2), int(m.group(1)) + 1), t, flags=re.S)
    t = re.sub(r"\[/?(box|grid|table|row|column|cells|item)[^]]*\]", "", t)
    parts = []
    for p in re.split(r"\n[ \t]*\n", t):
        p = p.strip().replace("\n", "<br>")
        if p:
            parts.append("<p>%s</p>" % p)
    b = "\n".join(parts)
    b = re.sub(r"<p>(<h[2-6]>.*?</h[2-6]>)</p>", lambda m: m.group(1), b)
    b = re.sub(r"\[\[IMG:([^]]+)\]\]", lambda m: '<img src="%s" alt="">' % m.group(1), b)
    b = re.sub(r"\[\[ENT:([^]]+)\]\]", lambda m: "<code>%s</code>" % m.group(1), b)
    b = re.sub(r"\[\[LINK:([^:]+):([^]]*)\]\]", lambda m: '<a class="wl" href="%s.html">%s</a>' % (m.group(1), m.group(2)), b)
    return b


def collect_roots(entries):
    kids = set()
    for e in entries.values():
        for c in e.get("children") or []:
            if c in entries:
                kids.add(c)
    return sorted((i for i in entries if i not in kids), key=lambda i: (entries[i].get("priority", 100), i))


def sidebar(entries, loc, ids, active, depth=0):
    out = []
    for i in ids:
        e = entries[i]
        cls = ("child " if depth else "") + ("active" if i == active else "")
        out.append('<a class="%s" href="%s.html">%s</a>' % (cls.strip(), i, html.escape(title(e, loc))))
        kids = [c for c in (e.get("children") or []) if c in entries]
        if kids:
            out.append(sidebar(entries, loc, kids, active, depth + 1))
    return "\n".join(out)


CSS = "body{margin:0;background:#101216;color:#c9d1d9;font-family:Segoe UI,Arial,sans-serif;line-height:1.55}" \
    ".wrap{display:flex;min-height:100vh}nav{flex:0 0 280px;background:#171a21;border-right:1px solid #2a2f3a;height:100vh;position:sticky;top:0;overflow-y:auto;padding:12px 0}" \
    ".brand{font-size:18px;font-weight:bold;color:#69c0ff;padding:0 16px 10px}nav a{display:block;color:#c9d1d9;text-decoration:none;padding:5px 16px;font-size:14px}" \
    "nav a.child{padding-left:30px;font-size:13px}nav a:hover{background:#222836}nav a.active{background:#2f6f8f;color:#fff}" \
    "main{flex:1;max-width:900px;padding:24px 40px}.card{background:#1b1f27;border:1px solid #2a2f3a;border-radius:8px;padding:8px 28px 20px}" \
    "h1,h2,h3,h4{color:#69c0ff}kbd{background:#2a2f3a;border:1px solid #3d4454;border-radius:4px;padding:1px 6px;font-size:12px}" \
    ".wl{color:#69c0ff}img{max-width:100%}code{background:#2a2f3a;border-radius:4px;padding:1px 5px}"


def render(page_title, body, nav):
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
            "<title>%s</title><style>%s</style></head>\n"
            "<body><div class=\"wrap\"><nav><div class=\"brand\">Panta-Rhei Wiki</div>%s</nav>\n"
            "<main><article class=\"card\">%s</article></main></div></body></html>"
            % (html.escape(page_title), CSS, nav, body))


def main():
    loc = load_locale()
    entries = load_entries()
    if not entries:
        sys.exit("No guide entries found in %s" % (RES / "Prototypes/Guidebook"))
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    roots = collect_roots(entries)
    images = set()
    for eid, e in entries.items():
        xml_path = (e.get("text") or "").lstrip("/")
        f = RES / xml_path
        if xml_path and f.is_file():
            body = xml_to_html(f.read_text(encoding="utf-8", errors="ignore"), images)
        else:
            body = "<p>Page text not found: %s</p>" % html.escape(xml_path)
        nav = sidebar(entries, loc, roots, eid)
        (OUT / (eid + ".html")).write_text(render(title(e, loc), body, nav), encoding="utf-8")
    first = roots[0] if roots else next(iter(entries))
    (OUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=%s.html"><a href="%s.html">Open wiki</a>' % (first, first),
        encoding="utf-8")
    print("Built %d pages, %d images" % (len(entries), len(images)))


if __name__ == "__main__":
    main()
