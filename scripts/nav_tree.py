#!/usr/bin/env python3
"""Rebuild the Guidebook sidebar like the in-game guidebook.

Scans every guideEntry prototype in the game prototypes (including fork
folders such as _DV, _Euphoria and _Floof), creates missing pages, and
builds the menu the same way the game does:
- roots are entries that are not a child of another entry;
- roots are sorted by priority, then by title;
- children stay in the order of their parent's children list;
- rule entries are hidden, except the core ruleset subtree.

Usage: python scripts/nav_tree.py <game-repo-dir> <site-dir>
"""
import html
import re
import sys
from pathlib import Path

import yaml

GAME = Path(sys.argv[1] if len(sys.argv) > 1 else "_game")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "site")
PROTO = GAME / "Resources" / "Prototypes"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as B

CSS = ("<style>"
       ".menu details.fld>summary>a{display:inline;padding:0;margin:0;color:inherit;"
       "font-size:inherit;font-weight:inherit;border-left:0;background:none;white-space:normal}"
       ".menu details.fld>summary>a:hover{background:none;color:#fff;text-decoration:underline}"
       ".menu details.fld>summary>a.current{color:var(--accent2);background:none}"
       "</style>")

LINK_RE = re.compile(r'<a class="[^"]*"[^>]*href="([^"]*)\.html"[^>]*>([^<]*)</a>')
MENU_START = '<div class="menu">'
CON_MARKER = '<div class="sec">Construction</div>'


def load_entries():
    entries = {}
    if not PROTO.is_dir():
        return entries
    for p in sorted(PROTO.rglob("*.yml")):
        try:
            docs = yaml.safe_load(p.read_text(encoding="utf-8", errors="ignore")) or []
        except Exception:
            continue
        if not isinstance(docs, list):
            continue
        for d in docs:
            if isinstance(d, dict) and d.get("type") == "guideEntry" and isinstance(d.get("id"), str):
                entries[d["id"]] = d
    return entries


def children_of(entries, eid):
    ch = entries.get(eid, {}).get("children")
    if not isinstance(ch, list):
        return []
    out = []
    for c in ch:
        if isinstance(c, str) and c in entries and c not in out:
            out.append(c)
    return out


def subtree_ids(entries, eid, seen=None):
    if seen is None:
        seen = set()
    if eid in seen:
        return seen
    seen.add(eid)
    for c in children_of(entries, eid):
        subtree_ids(entries, c, seen)
    return seen


def entry_title(eid, entries, loc, fallback):
    e = entries.get(eid)
    if e is None:
        return fallback
    try:
        return html.escape(B.title(e, loc))
    except Exception:
        return fallback


def render_node(entries, eid, titles, active, open_path, depth, allowed, seen):
    title = titles.get(eid, html.escape(eid))
    pad = 14 + depth * 14
    cur = " current" if eid == active else ""
    kids = [c for c in children_of(entries, eid)
            if c in allowed and c in titles and c not in seen]
    if not kids:
        return '<a class="kid%s" style="padding-left:%dpx" href="%s.html">%s</a>' % (cur, pad + 16, eid, title)
    is_open = eid in open_path
    out = ['<details class="fld"%s><summary style="padding-left:%dpx"><a class="pl%s" href="%s.html">%s</a></summary>' % (" open" if is_open else "", pad, cur, eid, title)]
    for c in kids:
        out.append(render_node(entries, c, titles, active, open_path, depth + 1, allowed, seen | {eid}))
    out.append("</details>")
    return "".join(out)


def extract_template():
    """Find menu markup and Construction tail from an existing page."""
    for f in sorted(OUT.glob("*.html")):
        if f.stem == "index":
            continue
        s = f.read_text(encoding="utf-8", errors="ignore")
        start = s.find(MENU_START)
        if start < 0:
            continue
        aside_end = s.find("</aside>", start)
        if aside_end < 0:
            continue
        menu_end = s.rfind("</div>", start, aside_end)
        if menu_end < 0:
            continue
        menu = s[start:menu_end + 6]
        con_pos = menu.find(CON_MARKER)
        if con_pos >= 0:
            tail = menu[con_pos:]
            tail = re.sub(r'(<a class="[^"]*) current"', r'\1"', tail)
            tail = tail.replace('<details class="fld" open>', '<details class="fld">')
        else:
            tail = "</div>"
        return menu, tail
    return None, "</div>"


def main():
    entries = load_entries()
    loc = B.load_locale()
    template_menu, tail = extract_template()
    if template_menu is None:
        print("No built pages found")
        return
    titles = {}
    gb_part = template_menu
    con_pos = template_menu.find(CON_MARKER)
    if con_pos >= 0:
        gb_part = template_menu[:con_pos]
    for mid, mtitle in LINK_RE.findall(gb_part):
        titles.setdefault(mid, mtitle)
    for eid in entries:
        titles[eid] = entry_title(eid, entries, loc, html.escape(eid))

    # Allowed ids: hide rule entries except the core ruleset subtree.
    core = None
    for cid in ("DeltaVRuleset", "DefaultRuleset"):
        if cid in entries:
            core = cid
            break
    if core is None:
        for eid, d in entries.items():
            if d.get("ruleEntry"):
                core = eid
                break
    allowed = {eid for eid, d in entries.items() if not d.get("ruleEntry")}
    if core:
        allowed.add(core)
        allowed |= subtree_ids(entries, core)

    child_ids = set()
    parents = {}
    for eid in entries:
        for c in children_of(entries, eid):
            child_ids.add(c)
            parents.setdefault(c, eid)

    roots = [eid for eid in entries if eid not in child_ids and eid in allowed and eid in titles]
    roots.sort(key=lambda e: (int(entries[e].get("priority") or 0), titles[e].lower()))
    others = sorted([eid for eid in titles if eid not in entries], key=lambda x: titles[x].lower())

    page_ids = [f.stem for f in sorted(OUT.glob("*.html")) if f.stem != "index"]
    for eid in entries:
        if eid not in page_ids:
            page_ids.append(eid)

    protos = None
    images = set()
    n = 0
    for eid in page_ids:
        open_path = set()
        cur = eid
        guard = 0
        while cur and guard < 100:
            open_path.add(cur)
            cur = parents.get(cur)
            guard += 1

        parts = [MENU_START, '<div class="sec">Guidebook</div>']
        seen = set()
        for r in roots:
            if r in seen:
                continue
            parts.append(render_node(entries, r, titles, eid, open_path, 0, allowed, seen))
            seen |= subtree_ids(entries, r)
        if others:
            parts.append('<div class="sec">Other pages</div>')
            for oid in others:
                oc = " current" if oid == eid else ""
                parts.append('<a class="kid%s" style="padding-left:30px" href="%s.html">%s</a>' % (oc, oid, titles[oid]))
        menu_html = "\n".join(parts) + "\n" + tail

        f = OUT / (eid + ".html")
        if f.exists():
            s = f.read_text(encoding="utf-8", errors="ignore")
            start = s.find(MENU_START)
            if start >= 0:
                aside_end = s.find("</aside>", start)
                menu_end = s.rfind("</div>", start, aside_end)
                if menu_end >= 0:
                    s = s[:start] + menu_html + s[menu_end + 6:]
            if "details.fld>summary>a" not in s:
                s = s.replace("</head>", CSS + "</head>", 1)
            f.write_text(s, encoding="utf-8")
        else:
            e = entries.get(eid, {})
            xml_path = (e.get("text") or "").lstrip("/")
            xf = B.RES / xml_path
            if xml_path and xf.is_file():
                if protos is None:
                    protos = B.load_prototypes()
                raw = xf.read_text(encoding="utf-8", errors="ignore")
                try:
                    body = B.xml_to_html(raw, images, protos, loc)
                except Exception:
                    body = "<p>Page could not be rendered.</p>"
            else:
                body = "<p>Page text not found: %s</p>" % html.escape(xml_path)
            plain_title = B.title(entries[eid], loc) if eid in entries else eid
            s = B.render(plain_title, body, menu_html)
            if "details.fld>summary>a" not in s:
                s = s.replace("</head>", CSS + "</head>", 1)
            f.write_text(s, encoding="utf-8")
        n += 1
    print("Page tree rebuilt in %d pages" % n)


if __name__ == "__main__":
    main()
