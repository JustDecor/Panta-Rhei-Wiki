#!/usr/bin/env python3
"""Rebuild the Guidebook sidebar as a game-like page tree.

Each guide entry that has children becomes an expandable folder that is
also a link to its own page. Leaf entries are plain links.

Usage: python scripts/nav_tree.py <game-repo-dir> <site-dir>
"""
import html
import re
import sys
from pathlib import Path

import yaml

GAME = Path(sys.argv[1] if len(sys.argv) > 1 else "_game")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "site")
GB = GAME / "Resources/Prototypes/Guidebook"

CSS = ("<style>"
       ".menu details.fld>summary>a{display:inline;padding:0;margin:0;color:inherit;"
       "font-size:inherit;font-weight:inherit;border-left:0;background:none;white-space:normal}"
       ".menu details.fld>summary>a:hover{background:none;color:#fff;text-decoration:underline}"
       ".menu details.fld>summary>a.current{color:var(--accent2);background:none}"
       "</style>")

LINK_RE = re.compile(r'<a class="[^"]*"[^>]*href="([^"]+)\.html"[^>]*>([^<]*)</a>')


def load_entries():
    entries = {}
    order = []
    if not GB.is_dir():
        return entries, order
    for p in sorted(GB.glob("*.yml")):
        try:
            docs = yaml.safe_load(p.read_text(encoding="utf-8", errors="ignore")) or []
        except Exception:
            continue
        if not isinstance(docs, list):
            continue
        for d in docs:
            if isinstance(d, dict) and d.get("type") == "guideEntry" and isinstance(d.get("id"), str):
                eid = d["id"]
                if eid not in entries:
                    order.append(eid)
                entries[eid] = d
    for eid, d in entries.items():
        par = d.get("parent")
        if isinstance(par, str) and par in entries:
            ch = entries[par].get("children")
            if not isinstance(ch, list):
                ch = []
                entries[par]["children"] = ch
            if eid not in ch:
                ch.append(eid)
    return entries, order


def children_of(entries, eid):
    ch = entries[eid].get("children")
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


def render_node(entries, eid, titles, active, depth, seen):
    title = titles.get(eid, html.escape(eid))
    pad = 14 + depth * 14
    cur = " current" if eid == active else ""
    kids = [c for c in children_of(entries, eid) if c in titles and c not in seen]
    if not kids:
        return '<a class="kid%s" style="padding-left:%dpx" href="%s.html">%s</a>' % (cur, pad + 16, eid, title)
    is_open = active in subtree_ids(entries, eid)
    out = ['<details class="fld"%s><summary style="padding-left:%dpx"><a class="pl%s" href="%s.html">%s</a></summary>' % (" open" if is_open else "", pad, cur, eid, title)]
    for c in kids:
        out.append(render_node(entries, c, titles, active, depth + 1, seen | {eid}))
    out.append("</details>")
    return "".join(out)


def main():
    entries, order = load_entries()
    n = 0
    for f in sorted(OUT.glob("*.html")):
        s = f.read_text(encoding="utf-8")
        if 'id="nav"' not in s or '<div class="menu">' not in s:
            continue
        start = s.find('<div class="menu">')
        aside_end = s.find("</aside>", start)
        if aside_end < 0:
            continue
        menu_end = s.rfind("</div>", start, aside_end)
        if menu_end < 0:
            continue
        menu = s[start:menu_end + 6]
        con_marker = '<div class="sec">Construction</div>'
        con_pos = menu.find(con_marker)
        gb_part = menu[:con_pos] if con_pos >= 0 else menu
        titles = {}
        for mid, mtitle in LINK_RE.findall(gb_part):
            titles.setdefault(mid, mtitle)
        active = f.stem
        child_ids = set()
        for eid in entries:
            for c in children_of(entries, eid):
                child_ids.add(c)
        roots = [eid for eid in order if eid not in child_ids and eid in titles]
        seen = set()
        parts = ['<div class="sec">Guidebook</div>']
        for r in roots:
            if r in seen:
                continue
            parts.append(render_node(entries, r, titles, active, 0, seen))
            seen |= subtree_ids(entries, r)
        for r in order:
            if r in seen or r not in titles:
                continue
            parts.append(render_node(entries, r, titles, active, 0, seen))
            seen |= subtree_ids(entries, r)
        others = sorted([eid for eid in titles if eid not in entries], key=lambda x: titles[x].lower())
        if others:
            parts.append('<div class="sec">Other pages</div>')
            for eid in others:
                cur = " current" if eid == active else ""
                parts.append('<a class="kid%s" style="padding-left:30px" href="%s.html">%s</a>' % (cur, eid, titles[eid]))
        if con_pos >= 0:
            new_menu = '<div class="menu">' + "\n".join(parts) + "\n" + menu[con_pos:]
        else:
            new_menu = '<div class="menu">' + "\n".join(parts) + "\n</div>"
        s = s[:start] + new_menu + s[menu_end + 6:]
        if "details.fld>summary>a" not in s:
            s = s.replace("</head>", CSS + "</head>", 1)
        f.write_text(s, encoding="utf-8")
        n += 1
    print("Page tree rebuilt in %d pages" % n)


if __name__ == "__main__":
    main()
