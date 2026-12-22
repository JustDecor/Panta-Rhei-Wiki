#!/usr/bin/env python3
"""Rebuild the Guidebook sidebar like the in-game guidebook.

Scans every guideEntry prototype in the game prototypes (including fork
folders such as _DV, _Euphoria and _Floof), creates missing pages, and
builds the menu the same way the game does:
- roots are entries that are not a child of another entry;
- roots are sorted by priority, then by title;
- children stay in the order of their parent's children list;
- rule entries are hidden, except the core ruleset subtree;
- rows use the game FancyTree colors and icons.

Usage: python scripts/nav_tree.py <game-repo-dir> <site-dir>
"""
import html
import math
import re
import shutil
import sys
from pathlib import Path

import yaml

GAME = Path(sys.argv[1] if len(sys.argv) > 1 else "_game")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "site")
PROTO = GAME / "Resources" / "Prototypes"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as B


# --- Game palette (Content.Client/Stylesheets/Palette/Palettes.cs, Colorspace) ---
def _srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _rgb_to_oklab(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    r, g, b = _srgb_to_lin(r), _srgb_to_lin(g), _srgb_to_lin(b)
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = (math.copysign(abs(x) ** (1 / 3), x) for x in (l, m, s))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bb = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, a, bb


def _oklab_to_hex(L, a, b):
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    vals = [round(_lin_to_srgb(c) * 255) for c in (r, g, bl)]
    return "#%02x%02x%02x" % tuple(vals)


def _palette(hex_color, lightness_shift=0.05, chroma_shift=0.0):
    L0, a0, b0 = _rgb_to_oklab(hex_color)
    C0 = math.hypot(a0, b0)

    def shift(L, a, b, factor):
        C = math.hypot(a, b)
        C2 = max(0.0, C + chroma_shift * factor)
        k = C2 / C if C > 0 else 0.0
        return _oklab_to_hex(max(0.0, min(1.0, L + lightness_shift * factor)), a * k, b * k)

    element = shift(L0, a0, b0, -1)
    eL, ea, eb = _rgb_to_oklab(element)
    hovered = shift(eL, ea, eb, 1)
    bL, ba, bb = _rgb_to_oklab(shift(L0, a0, b0, -3))
    bg_light = shift(bL, ba, bb, 1)
    bg_dark = shift(bL, ba, bb, -1)
    return {
        "base": hex_color,
        "element": element,
        "hovered": hovered,
        "background": shift(L0, a0, b0, -3),
        "background_light": bg_light,
        "background_dark": bg_dark,
        "text": hex_color,
        "text_dark": shift(L0, a0, b0, -1),
    }


PRIMARY = _palette("#4f5376", 0.05, 0.0045)   # Palettes.Navy
SECONDARY = _palette("#545562", 0.05, 0.0)    # Palettes.Slate
HIGHLIGHT = _palette("#a88b5e", 0.05, 0.0)    # Palettes.Gold

STYLE = ("""<style>/* game-ui */
@font-face{font-family:'Noto Sans';src:url('assets/ui/NotoSans-Regular.ttf') format('truetype');font-weight:400;font-style:normal;font-display:swap}
@font-face{font-family:'Noto Sans';src:url('assets/ui/NotoSans-Bold.ttf') format('truetype');font-weight:700;font-style:normal;font-display:swap}
@font-face{font-family:'Noto Sans';src:url('assets/ui/NotoSans-Italic.ttf') format('truetype');font-weight:400;font-style:italic;font-display:swap}
@font-face{font-family:'Noto Sans';src:url('assets/ui/NotoSans-BoldItalic.ttf') format('truetype');font-weight:700;font-style:italic;font-display:swap}
@font-face{font-family:'Boxfont Round';src:url('assets/ui/BoxfontRound.ttf') format('truetype');font-weight:400;font-style:normal;font-display:swap}
:root{
--bg:__SIDE__;--panel:__PANEL__;--panel2:__ROW_EVEN__;--line:#3b3e56;--tree-line:#7a7e93;--txt:#ffffff;--dim:#a9abb8;
--accent:__GOLD__;--accent2:__GOLD__;
--row-even:__ROW_EVEN__;--row-odd:__ROW_ODD__;--row-sel:__SELECTED__;--row-hover:__HOVERED__;--side:__SIDE__;
}
*{box-sizing:border-box}
body{margin:0;background:__PANEL__;color:#fff;font-family:'Noto Sans',Roboto,Arial,sans-serif;font-size:15px;line-height:1.55;min-height:100vh}
.app{display:flex;max-width:1240px;margin:0 auto;min-height:100vh;background:__PANEL__;border-left:1px solid var(--line);border-right:1px solid var(--line);box-shadow:none}
aside{width:280px;flex:0 0 280px;background:__SIDE__;border-right:1px solid var(--line);position:sticky;top:0;height:100vh;overflow-y:auto;padding:0 0 40px}
.logo{padding:8px 12px 8px;font-family:'Boxfont Round','Noto Sans',sans-serif;font-size:17px;font-weight:400;color:__GOLD__;letter-spacing:.03em;border-bottom:1px solid var(--line);margin-bottom:0;background:__SIDE__}
.logo span{display:block;font-family:'Noto Sans',sans-serif;font-size:10px;color:#8b8d9c;text-transform:uppercase;letter-spacing:.14em}
.menu{padding:2px 0 6px}
.menu a{display:flex;align-items:center;min-height:26px;text-decoration:none;color:#fff;padding:4px 10px;font-size:14px;line-height:1.3;border-left:0;border-radius:0}
.menu a:hover{background-color:var(--row-hover);color:#fff}
.menu .r-even{background-color:var(--row-even)}
.menu .r-odd{background-color:var(--row-odd)}
.menu a.current{background-color:var(--row-sel);color:#fff;border-left:0}
.menu a.kid{font-size:14px;padding-top:4px;padding-bottom:4px}
.menu a.kid::before{content:"";display:inline-block;flex:0 0 16px;width:16px;height:16px;margin-right:2px;background:url('assets/ui/triangle_right_hollow.svg.png') center/10px 10px no-repeat;filter:brightness(0) invert(1)}
.menu details.fld{margin:0}
.menu details.fld>summary{display:flex;align-items:center;cursor:pointer;list-style:none;padding:4px 10px 4px 14px;min-height:26px;font-size:14px;font-weight:400;color:#fff;border-left:0;user-select:none;white-space:normal;overflow:visible;text-overflow:clip;line-height:1.3;border-radius:0}
.menu details.fld>summary::-webkit-details-marker{display:none}
.menu details.fld>summary::marker{content:""}
.menu details.fld>summary::before{content:"";display:inline-block;flex:0 0 16px;width:16px;height:16px;margin-right:2px;background:url('assets/ui/triangle_right.png') center/10px 10px no-repeat;filter:brightness(0) invert(1);transform:rotate(0deg);transition:transform .15s ease}
.menu details.fld[open]>summary::before{background-image:url('assets/ui/triangle_right.png');transform:rotate(90deg)}
.menu details.fld>summary:hover{background-color:var(--row-hover)}
.menu details.fld>summary.current{background-color:var(--row-sel)}
.menu details.fld>summary>a{display:inline-flex;align-items:center;padding:0!important;margin:0;color:inherit!important;font-size:inherit!important;font-weight:inherit!important;border-left:0!important;background:none!important;white-space:normal;min-height:0;line-height:inherit;text-decoration:none;flex:1 1 auto}
.menu details.fld>summary>a:hover{background:none!important;color:#fff!important;text-decoration:none}
.menu details.fld>summary>a.current{color:inherit!important;background:none!important}
.menu .sec{margin:8px 10px 2px;padding-top:8px;border-top:1px solid var(--line);font-family:'Noto Sans',sans-serif;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.12em;color:__GOLD__}
.menu .sec:first-child{border-top:0;padding-top:4px;margin-top:0}
.searchbox{background:__SIDE__!important;padding:6px 10px 8px!important;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:3}
#navsearch{width:100%!important;padding:5px 8px!important;border:1px solid var(--line)!important;border-radius:2px!important;background:__PANEL__!important;color:#fff!important;font-family:'Noto Sans',sans-serif!important;font-size:13px!important;outline:none}
#navsearch::placeholder{color:#808080}
#navsearch:focus{border-color:__GOLD__!important}
main{background:__PANEL__}
.topbar{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:8px;padding:6px 10px;background:__SIDE__;border-bottom:1px solid var(--line);font-size:12px;color:__GOLD__;text-transform:none;letter-spacing:0;min-width:0}
.menubtn{display:inline-flex;align-items:center;justify-content:center;width:28px;height:26px;flex:0 0 28px;border:1px solid var(--line);border-radius:2px;background:__SELECTED__;color:#fff;font-size:15px;line-height:1;cursor:pointer;padding:0}
.menubtn:hover{background:var(--row-hover);color:#fff}
.pagetitle{font-family:'Boxfont Round','Noto Sans',sans-serif;font-size:13px;color:__GOLD__;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.doc{padding:10px 44px 56px;max-width:920px}
h1,h2,h3,h4{color:__GOLD__;font-weight:700;line-height:1.3;margin:1.1em 0 .4em}
h1{font-size:20px}
h2{font-size:18px;border-bottom:1px solid var(--line);padding-bottom:6px}
h3{font-size:15px}
h4{font-size:14px}
p{margin:.7em 0;color:#fff}
.lead{color:var(--dim)}
a.wl{color:#8fc7ff;text-decoration:none;border-bottom:1px dashed rgba(143,199,255,.55)}
a.wl:hover{color:#fff;border-bottom-style:solid}
kbd{display:inline-block;background:__ROW_EVEN__;border:1px solid var(--line);border-bottom-width:2px;border-radius:2px;padding:0 6px;font-family:Consolas,monospace;font-size:12px;color:#fff}
code{background:__ROW_ODD__;border-radius:2px;padding:1px 6px;font-family:Consolas,monospace;font-size:13px;color:#f0d28a}
img{max-width:100%;border-radius:2px}
.ent{display:inline-flex;align-items:center;gap:7px;background:__ROW_ODD__;border:1px solid var(--line);border-radius:2px;padding:1px 9px 1px 4px;margin:2px 2px;font-size:13px;vertical-align:middle;color:#fff}
.ic{width:28px;height:28px;image-rendering:pixelated;object-fit:contain;flex:0 0 28px}
table{width:100%;border-collapse:collapse;margin:14px 0;background:__ROW_ODD__;border:1px solid var(--line);border-radius:2px;overflow:hidden}
th{background:__ROW_EVEN__;color:__GOLD__;text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.08em}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:middle;font-size:14px}
hr{border:0;border-top:1px solid var(--line);margin:6px 0}
@media(min-width:801px){body.nav-closed aside{display:none}}
@media(max-width:800px){.app{flex-direction:column}aside{position:fixed;top:0;left:0;bottom:0;height:100vh;width:min(86vw,310px);flex:none;z-index:60;transform:translateX(-105%);transition:transform .2s ease;border-right:1px solid var(--line);border-bottom:0;padding:0 0 40px}body.nav-open aside{transform:none;box-shadow:0 0 60px rgba(0,0,0,.8)}body.nav-open .backdrop{display:block}.backdrop{position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:55}.topbar{padding:6px 10px}.doc{padding:6px 16px 56px}h1{font-size:18px}h2{font-size:16px}th,td{padding:7px 8px;font-size:13px}}
</style>"""
    .replace("__SIDE__", SECONDARY["background_dark"])
    .replace("__PANEL__", SECONDARY["background"])
    .replace("__ROW_EVEN__", SECONDARY["background_light"])
    .replace("__ROW_ODD__", SECONDARY["background"])
    .replace("__SELECTED__", PRIMARY["element"])
    .replace("__HOVERED__", PRIMARY["hovered"])
    .replace("__GOLD__", HIGHLIGHT["text"]))

LINK_RE = re.compile(r'<a class="[^"]*"[^>]*href="([^"]*)\.html"[^>]*>([^<]*)</a>')
MENU_START = '<div class="menu">'
CON_MARKER = '<div class="sec">Construction</div>'


def load_entries():
    entries = {}
    if not PROTO.is_dir():
        return entries
    for p in sorted(PROTO.rglob("*.yml")):
        try:
            docs = yaml.load(p.read_text(encoding="utf-8", errors="ignore"), Loader=B.GraphLoader) or []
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


def _tree_bg(depth, is_last, guides):
    """CSS background layers that draw the tree branch lines for one row."""
    line = "var(--tree-line,#7a7e93)"
    imgs, poss, sizes = [], [], []
    for i in range(max(0, depth - 1)):
        if i < len(guides) and guides[i]:
            x = 22 + 16 * i
            imgs.append("linear-gradient(%s,%s)" % (line, line))
            poss.append("%dpx 0" % x)
            sizes.append("1px 100%")
    if depth > 0:
        x = 22 + 16 * (depth - 1)
        imgs.append("linear-gradient(%s,%s)" % (line, line))
        poss.append("%dpx 0" % x)
        sizes.append("1px 50%" if is_last else "1px 100%")
        imgs.append("linear-gradient(%s,%s)" % (line, line))
        poss.append("%dpx 50%%" % x)
        sizes.append("8px 1px")
    if not imgs:
        return ""
    return ("background-image:%s;background-position:%s;background-size:%s;background-repeat:%s;"
            % (",".join(imgs), ",".join(poss), ",".join(sizes), ",".join(["no-repeat"] * len(imgs))))


def render_node(entries, eid, titles, active, open_path, depth, allowed, seen, row, guides=None, is_last=False):
    if guides is None:
        guides = []
    title = titles.get(eid, html.escape(eid))
    pad = 14 + depth * 16
    cur = " current" if eid == active else ""
    rc = " r-even" if row[0] % 2 == 0 else " r-odd"
    row[0] += 1
    bg = _tree_bg(depth, is_last, guides)
    kids = [c for c in children_of(entries, eid)
            if c in allowed and c in titles and c not in seen]
    if not kids:
        return '<a class="kid%s%s" style="padding-left:%dpx;%s" href="%s.html">%s</a>' % (cur, rc, pad, bg, eid, title)
    is_open = eid in open_path
    out = ['<details class="fld"%s><summary class="%s" style="padding-left:%dpx;%s"><a class="pl%s" href="%s.html">%s</a></summary>' % (" open" if is_open else "", rc.strip(), pad, bg, cur, eid, title)]
    child_guides = guides + ([not is_last] if depth > 0 else [])
    for idx, c in enumerate(kids):
        out.append(render_node(entries, c, titles, active, open_path, depth + 1, allowed, seen | {eid}, row, child_guides, idx == len(kids) - 1))
    out.append("</details>")
    return "".join(out)


def copy_ui_assets():
    dst = OUT / "assets" / "ui"
    files = {
        "Resources/Fonts/NotoSans/NotoSans-Regular.ttf": "NotoSans-Regular.ttf",
        "Resources/Fonts/NotoSans/NotoSans-Bold.ttf": "NotoSans-Bold.ttf",
        "Resources/Fonts/NotoSans/NotoSans-Italic.ttf": "NotoSans-Italic.ttf",
        "Resources/Fonts/NotoSans/NotoSans-BoldItalic.ttf": "NotoSans-BoldItalic.ttf",
        "Resources/Fonts/Boxfont-round/Boxfont Round.ttf": "BoxfontRound.ttf",
        "Resources/Textures/Interface/Nano/triangle_right.png": "triangle_right.png",
        "Resources/Textures/Interface/Nano/inverted_triangle.svg.png": "inverted_triangle.svg.png",
        "Resources/Textures/Interface/Nano/triangle_right_hollow.svg.png": "triangle_right_hollow.svg.png",
    }
    for src_rel, name in files.items():
        src = GAME / src_rel
        if src.is_file():
            dst.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst / name)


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


def inject_style(s):
    if "/* game-ui */" in s:
        return re.sub(r"<style>/\* game-ui \*/.*?</style>", lambda m: STYLE, s, count=1, flags=re.S)
    return s.replace("</head>", STYLE + "</head>", 1)


def main():
    entries = load_entries()
    loc = B.load_locale()
    template_menu, tail = extract_template()
    if template_menu is None:
        print("No built pages found")
        return
    copy_ui_assets()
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
        row = [0]
        for r in roots:
            if r in seen:
                continue
            parts.append(render_node(entries, r, titles, eid, open_path, 0, allowed, seen, row))
            seen |= subtree_ids(entries, r)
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
            s = inject_style(s)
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
            s = inject_style(s)
            f.write_text(s, encoding="utf-8")
        n += 1
    print("Page tree rebuilt in %d pages" % n)


if __name__ == "__main__":
    main()
