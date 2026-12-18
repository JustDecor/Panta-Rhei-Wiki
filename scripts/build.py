#!/usr/bin/env python3
"""Build the Panta-Rhei wiki from the game repository files.

Usage: python scripts/build.py <game-repo-dir> <output-dir>
"""
import html
import re
import shutil
import sys
import traceback
from pathlib import Path

import yaml

GAME = Path(sys.argv[1] if len(sys.argv) > 1 else "_game")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "site")
RES = GAME / "Resources"


class GraphLoader(yaml.SafeLoader):
    """YAML loader that ignores unknown tags such as !type:SnapToGrid."""


def _unknown(loader, suffix, node):
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_scalar(node)


GraphLoader.add_multi_constructor("!", _unknown)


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


def pretty(name):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))


def load_prototypes():
    """Collect entity and stack names and sprites from prototype YAML files."""
    protos = {}
    root = RES / "Prototypes"
    if not root.exists():
        return protos
    for p in root.rglob("*.yml"):
        try:
            docs = yaml.safe_load(p.read_text(encoding="utf-8", errors="ignore")) or []
        except Exception:
            continue
        if not isinstance(docs, list):
            continue
        for d in docs:
            try:
                if not isinstance(d, dict) or not isinstance(d.get("id"), str):
                    continue
                t = str(d.get("type", ""))
                if not t.startswith("entity") and t != "stack":
                    continue
                info = protos.setdefault(d["id"], {"name": None, "sprite": None, "state": None})
                if isinstance(d.get("name"), str):
                    info["name"] = d["name"]
                comps = d.get("components")
                if not isinstance(comps, list):
                    continue
                for comp in comps:
                    if isinstance(comp, dict) and comp.get("type") == "Sprite":
                        sp, st = comp.get("sprite"), comp.get("state")
                        layers = comp.get("layers")
                        if not sp and isinstance(layers, list) and layers and isinstance(layers[0], dict):
                            sp, st = layers[0].get("sprite"), layers[0].get("state")
                        if isinstance(sp, str) and sp:
                            info["sprite"] = sp
                            info["state"] = str(st) if st else None
            except Exception:
                continue
    return protos


def proto_name(pid, protos, loc):
    try:
        n = None
        if isinstance(pid, str) and pid in protos:
            n = protos[pid].get("name")
        if isinstance(n, str) and n:
            name = loc.get(n, n)
            if "{" in name or "->" in name or "\n" in name:
                key = n[6:] if n.startswith("stack-") else n
                return pretty(key).replace("-", " ")
            return name
        return pretty(pid).replace("-", " ")
    except Exception:
        return pretty(pid)


def proto_icon(pid, protos, images):
    try:
        if not isinstance(pid, str) or pid not in protos:
            return None
        info = protos[pid]
        sp, st = info.get("sprite"), info.get("state")
        if not sp:
            return None
        rel = sp.lstrip("/")
        folder = RES / "Textures" / rel
        if not folder.is_dir():
            return None
        state = str(st) if st else "icon"
        f = folder / (state + ".png")
        if not f.is_file():
            return None
        out_rel = "assets/sprites/" + rel + "/" + state + ".png"
        target = OUT / out_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
        images.add(out_rel)
        return out_rel
    except Exception:
        return None


def load_graphs():
    graphs = []
    root = RES / "Prototypes/Recipes/Construction/Graphs"
    if not root.exists():
        return graphs
    for p in sorted(root.rglob("*.yml")):
        try:
            docs = yaml.load(p.read_text(encoding="utf-8", errors="ignore"), Loader=GraphLoader) or []
        except Exception as exc:
            print("Skip graph %s: %s" % (p.name, exc))
            continue
        if not isinstance(docs, list):
            continue
        for d in docs:
            if isinstance(d, dict) and d.get("type") == "constructionGraph" and isinstance(d.get("id"), str):
                rel = p.relative_to(root).with_suffix("")
                key = "graph-" + str(rel).replace("/", "-")
                graphs.append({"key": key, "id": d["id"], "folder": rel.parts[0] if len(rel.parts) > 1 else "other", "doc": d})
    return graphs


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


def enc(pid, protos, loc, images):
    icon = proto_icon(pid, protos, images)
    name = html.escape(proto_name(pid, protos, loc))
    if icon:
        return '<span class="ent"><img class="ic" src="%s" alt="">%s</span>' % (icon, name)
    return '<span class="ent">%s</span>' % name


def xml_to_html(raw, images, protos, loc):
    t = "\n".join(l for l in raw.splitlines() if not l.lstrip().startswith("#") or l.lstrip().startswith("# ") or l.lstrip().startswith("## "))
    t = re.sub(r"(?m)^(#{1,6})[ ]+(.+)$", lambda m: "[head=%d]%s[/head]" % (min(len(m.group(1)), 5), m.group(2).strip()), t)
    t = re.sub(r'<icon[ ]+src="([^"]+)"[ ]*/>', r'[icon src="\1"/]', t)
    t = re.sub(r'<GuideEntityEmbed[ ]+Entity="([^"]+)"[ ]*/>', r'[[ENT|\1]]', t)
    t = re.sub(r'</?[A-Za-z][^>]*>', "", t)

    def img(m):
        r = copy_img(m.group(1), images)
        return "[[IMG|%s]]" % r if r else ""

    t = re.sub(r'\[icon[ ]+src="([^"]+)"[ ]*/?\]', img, t)

    def link(m):
        label = m.group(1) or m.group(2)
        target = m.group(3)
        if target.startswith("http://") or target.startswith("https://"):
            return "[[EXT|%s|%s]]" % (target, label)
        return "[[LINK|%s|%s]]" % (target, label)

    t = re.sub(r'\[textlink=(?:"([^"]*)"|([^] ]+))[ ]+link="([^"]+)"[ ]*/?\]', link, t)
    t = t.replace("\\n", "\n")
    t = html.escape(t, quote=False)
    t = t.replace("[bolditalic]", "<b><i>").replace("[/bolditalic]", "</i></b>")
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
    b = re.sub(r"\[\[IMG\|([^]]+)\]\]", lambda m: '<img src="%s" alt="">' % m.group(1), b)
    b = re.sub(r"\[\[ENT\|([^]]+)\]\]", lambda m: enc(m.group(1), protos, loc, images), b)
    b = re.sub(r"\[\[EXT\|([^|]+)\|([^]]*)\]\]", lambda m: '<a class="wl" href="%s" target="_blank" rel="noopener">%s</a>' % (m.group(1), m.group(2)), b)
    b = re.sub(r"\[\[LINK\|([^|]+)\|([^]]*)\]\]", lambda m: '<a class="wl" href="%s.html">%s</a>' % (m.group(1), m.group(2)), b)
    return b


def graph_to_html(g, protos, loc, images):
    doc = g["doc"]
    nodes = doc.get("graph") or []
    ids = {}
    for n in nodes:
        if isinstance(n, dict) and n.get("entity"):
            ids[n.get("node")] = n["entity"]

    def item(node_id):
        pid = ids.get(node_id)
        if not pid:
            return html.escape(pretty(node_id or "?"))
        return enc(pid, protos, loc, images)

    rows = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        for e in n.get("edges") or []:
            if not isinstance(e, dict):
                continue
            steps = []
            for s in e.get("steps") or []:
                if not isinstance(s, dict):
                    continue
                bits = []
                if s.get("material"):
                    bits.append("<b>%s</b> × %s" % (html.escape(proto_name(s["material"], protos, loc)), s.get("amount", "?")))
                if s.get("tool"):
                    bits.append("tool: %s" % html.escape(pretty(s["tool"])))
                if s.get("doAfter"):
                    bits.append("%ss" % s["doAfter"])
                if bits:
                    steps.append(" · ".join(bits))
            rows.append("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (item(n.get("node")), "<br>".join(steps) or "—", item(e.get("to"))))
    table = '<table><tr><th>From</th><th>Steps</th><th>To</th></tr>%s</table>' % "".join(rows)
    return '<h2>%s</h2><p class="lead">Construction graph <code>%s</code>. Rows show how one item turns into another.</p>%s' % (html.escape(g["id"]), html.escape(g["id"]), table)


def collect_roots(entries):
    kids = set()
    for e in entries.values():
        for c in e.get("children") or []:
            if c in entries:
                kids.add(c)
    return sorted((i for i in entries if i not in kids), key=lambda i: (entries[i].get("priority", 100), i))


def parent_map(entries):
    pm = {}
    for eid, e in entries.items():
        for c in e.get("children") or []:
            if c in entries:
                pm.setdefault(c, eid)
    return pm


def kids_html(entries, loc, ids, active):
    out = []
    for i in ids:
        cls = "kid" + (" current" if i == active else "")
        out.append('<a class="%s" href="%s.html">%s</a>' % (cls, i, html.escape(title(entries[i], loc))))
        kids = [c for c in (entries[i].get("children") or []) if c in entries]
        if kids:
            out.append('<div class="kids">%s</div>' % kids_html(entries, loc, kids, active))
    return "".join(out)


def sidebar(entries, loc, roots, active, graphs, active_graph, pm):
    chain = set()
    cur = active
    while cur in pm:
        chain.add(pm[cur])
        cur = pm[cur]
    parts = ['<div class="menu">']
    for root in roots:
        open_root = root == active or root in chain
        cls = "root" + (" open" if open_root else "") + (" current" if root == active else "")
        parts.append('<a class="%s" href="%s.html">%s</a>' % (cls, root, html.escape(title(entries[root], loc))))
        if open_root:
            kids = [c for c in (entries[root].get("children") or []) if c in entries]
            if kids:
                parts.append('<div class="kids">%s</div>' % kids_html(entries, loc, kids, active))
    if graphs:
        parts.append('<div class="sec">Construction</div>')
        folder = None
        for g in graphs:
            if g["folder"] != folder:
                folder = g["folder"]
                parts.append('<div class="folder">%s</div>' % html.escape(pretty(folder)))
            cls = "g" + (" current" if g["key"] == active_graph else "")
            parts.append('<a class="%s" href="%s.html">%s</a>' % (cls, g["key"], html.escape(pretty(g["id"]))))
    parts.append("</div>")
    return "\n".join(parts)


CSS = """:root{--bg:#0d0f13;--panel:#151920;--panel2:#1b212b;--line:#2b3442;--txt:#cdd6e0;--dim:#8894a3;--accent:#4fc3f7;--accent2:#7fe3ff}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(circle at 50% 0,#1b2634,#0b0d11 70%);color:var(--txt);font-family:'Segoe UI',Roboto,Arial,sans-serif;font-size:15px;line-height:1.6;min-height:100vh}
.app{display:flex;max-width:1240px;margin:0 auto;min-height:100vh;background:var(--panel);border-left:1px solid var(--line);border-right:1px solid var(--line);box-shadow:0 0 40px rgba(0,0,0,.6)}
aside{width:270px;flex:0 0 270px;background:linear-gradient(180deg,#141922,#10141b);border-right:1px solid var(--line);position:sticky;top:0;height:100vh;overflow-y:auto;padding:14px 0}
.logo{padding:4px 16px 14px;font-size:17px;font-weight:700;color:#fff;letter-spacing:.02em;border-bottom:1px solid var(--line);margin-bottom:8px}
.logo span{display:block;font-size:11px;color:var(--accent);text-transform:uppercase;letter-spacing:.14em}
.menu a{display:block;text-decoration:none;color:#b8c3cf;padding:7px 16px;font-size:14px;border-left:3px solid transparent}
.menu a:hover{background:#1d2531;color:#fff}
.menu a.current{background:#1f2c3b;color:var(--accent2);border-left-color:var(--accent)}
.menu a.root{font-weight:600;color:#dbe4ee}
.menu a.root.current{color:var(--accent2);border-left-color:var(--accent)}
.menu a.root.open:not(.current){border-left-color:#31465c}
.menu .kid{padding-left:30px;font-size:13px}
.menu .kids .kids .kid{padding-left:44px}
.menu .kids .kids .kids .kid{padding-left:58px}
.menu .sec{margin:16px 16px 4px;padding-top:12px;border-top:1px solid var(--line);font-size:11px;text-transform:uppercase;letter-spacing:.12em;color:var(--accent)}
.menu .folder{padding:9px 16px 2px;font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.08em}
.menu a.g{padding:5px 16px 5px 26px;font-size:13px}
main{flex:1;min-width:0;display:flex;flex-direction:column}
.top{padding:22px 44px 0;font-size:12px;color:var(--dim);text-transform:uppercase;letter-spacing:.14em}
.doc{padding:6px 44px 56px;max-width:920px}
h1,h2,h3,h4{color:var(--accent2);font-weight:600;line-height:1.3;margin:1.1em 0 .4em}
h2{font-size:25px;border-bottom:1px solid var(--line);padding-bottom:8px}
h3{font-size:19px}h4{font-size:16px;color:#a9d8f0}
p{margin:.7em 0}
.lead{color:var(--dim)}
a.wl{color:var(--accent);text-decoration:none;border-bottom:1px dashed rgba(79,195,247,.55)}
a.wl:hover{color:#fff;border-bottom-style:solid}
kbd{display:inline-block;background:#232c39;border:1px solid #3a4658;border-bottom-width:2px;border-radius:4px;padding:0 6px;font-family:Consolas,monospace;font-size:12px;color:#e6eef6}
code{background:#222a35;border-radius:4px;padding:1px 6px;font-family:Consolas,monospace;font-size:13px;color:#ffd479}
img{max-width:100%;border-radius:6px}
.ent{display:inline-flex;align-items:center;gap:7px;background:#1c2430;border:1px solid var(--line);border-radius:6px;padding:1px 9px 1px 4px;margin:2px 2px;font-size:13px;vertical-align:middle;color:#dbe4ee}
.ic{width:28px;height:28px;image-rendering:pixelated;object-fit:contain;flex:0 0 28px}
table{width:100%;border-collapse:collapse;margin:14px 0;background:var(--panel2);border:1px solid var(--line);border-radius:8px;overflow:hidden}
th{background:#1f2a38;color:var(--accent2);text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.08em}
th,td{padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:middle;font-size:14px}
hr{border:0;border-top:1px solid var(--line);margin:6px 0}
@media(max-width:800px){.app{flex-direction:column}aside{position:static;width:100%;height:auto;flex:none;border-right:0;border-bottom:1px solid var(--line)}.doc,.top{padding-left:18px;padding-right:18px}}"""


def render(page_title, body, nav):
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
            "<title>%s</title><style>%s</style></head>\n"
            "<body><div class=\"app\"><aside><div class=\"logo\">Panta-Rhei<span>Guidebook</span></div>%s</aside>\n"
            "<main><div class=\"top\">%s</div><article class=\"doc\">%s</article></main></div></body></html>"
            % (html.escape(page_title), CSS, nav, html.escape(page_title), body))


def main():
    loc = load_locale()
    entries = load_entries()
    if not entries:
        sys.exit("No guide entries found in %s" % (RES / "Prototypes/Guidebook"))
    protos = load_prototypes()
    print("Prototypes loaded: %d" % len(protos))
    graphs = load_graphs()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    roots = collect_roots(entries)
    pm = parent_map(entries)
    images = set()
    for eid, e in entries.items():
        xml_path = (e.get("text") or "").lstrip("/")
        f = RES / xml_path
        if xml_path and f.is_file():
            raw = f.read_text(encoding="utf-8", errors="ignore")
            try:
                body = xml_to_html(raw, images, protos, loc)
            except Exception:
                print("Failed page %s: %s" % (eid, traceback.format_exc().splitlines()[-1]))
                body = "<pre>%s</pre>" % html.escape(raw)
        else:
            body = "<p>Page text not found: %s</p>" % html.escape(xml_path)
        nav = sidebar(entries, loc, roots, eid, graphs, None, pm)
        (OUT / (eid + ".html")).write_text(render(title(e, loc), body, nav), encoding="utf-8")
    for g in graphs:
        nav = sidebar(entries, loc, roots, None, graphs, g["key"], pm)
        nav_title = "%s / %s" % (pretty(g["folder"]), pretty(g["id"]))
        try:
            gbody = graph_to_html(g, protos, loc, images)
        except Exception:
            print("Failed graph %s: %s" % (g["key"], traceback.format_exc().splitlines()[-1]))
            gbody = "<p>Graph could not be rendered.</p>"
        (OUT / (g["key"] + ".html")).write_text(render(nav_title, gbody, nav), encoding="utf-8")
    first = roots[0] if roots else next(iter(entries))
    (OUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=%s.html"><a href="%s.html">Open wiki</a>' % (first, first),
        encoding="utf-8")
    print("Built %d pages, %d graphs, %d images, %d prototypes" % (len(entries), len(graphs), len(images), len(protos)))


if __name__ == "__main__":
    main()
