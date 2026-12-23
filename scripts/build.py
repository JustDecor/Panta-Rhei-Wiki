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
    paths = sorted((RES / "Locale").rglob("*.ftl"), key=lambda p: (0 if "uk-UA" in p.parts else 1, str(p)))
    for p in paths:
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                strings.setdefault(k.strip(), re.sub(r"\[[^]]*\]", "", v).strip())
    return strings

def load_entries():
    entries = {}
    for p in sorted((RES / "Prototypes/Guidebook").rglob("*.yml")):
        try:
            docs = yaml.load(p.read_text(encoding="utf-8", errors="ignore"), Loader=GraphLoader) or []
        except Exception:
            continue
        if not isinstance(docs, list):
            continue
        for d in docs:
            if isinstance(d, dict) and d.get("type") == "guideEntry" and "id" in d:
                entries[d["id"]] = d
    return entries

def pretty(name):
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name))

def load_prototypes():
    """Collect entity and stack names and sprites from prototype YAML files.

    Parent prototypes are resolved so inherited names and sprites are kept.
    """
    raw = {}
    root = RES / "Prototypes"
    if not root.exists():
        return {}
    for p in root.rglob("*.yml"):
        try:
            docs = yaml.load(p.read_text(encoding="utf-8", errors="ignore"), Loader=GraphLoader) or []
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
                pid = d["id"]
                info = raw.setdefault(pid, {"name": None, "sprite": None, "state": None, "parent": None, "abstract": None})
                if isinstance(d.get("name"), str):
                    info["name"] = d["name"]
                if "abstract" in d:
                    info["abstract"] = d.get("abstract")
                parents = d.get("parent")
                if isinstance(parents, str):
                    parents = [parents]
                if isinstance(parents, list):
                    info["parent"] = [x for x in parents if isinstance(x, str)]
                comps = d.get("components")
                if isinstance(comps, list):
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

    cache = {}
    resolving = set()

    def resolve(pid):
        if pid in cache:
            return cache[pid]
        r = raw.get(pid)
        if not r:
            cache[pid] = {"name": None, "sprite": None, "state": None, "abstract": None}
            return cache[pid]
        if pid in resolving:
            out = {"name": r.get("name"), "sprite": r.get("sprite"), "state": r.get("state"), "abstract": r.get("abstract")}
            cache[pid] = out
            return out
        resolving.add(pid)
        name = r.get("name")
        sprite = r.get("sprite")
        state = r.get("state")
        abstract = r.get("abstract")
        for parent in (r.get("parent") or []):
            if not isinstance(parent, str):
                continue
            pinfo = resolve(parent)
            if name is None and pinfo.get("name") is not None:
                name = pinfo.get("name")
            if sprite is None and pinfo.get("sprite") is not None:
                sprite = pinfo.get("sprite")
                if state is None:
                    state = pinfo.get("state")
            if abstract is None and pinfo.get("abstract") is not None:
                abstract = pinfo.get("abstract")
        resolving.discard(pid)
        out = {"name": name, "sprite": sprite, "state": state, "abstract": abstract}
        cache[pid] = out
        return out

    protos = {}
    for pid in raw:
        info = resolve(pid)
        protos[pid] = {"name": info.get("name"), "sprite": info.get("sprite"), "state": info.get("state")}
    return protos

def proto_name(pid, protos, loc):
    try:
        n = None
        if isinstance(pid, str) and pid in protos:
            n = protos[pid].get("name")
        if isinstance(n, str) and n:
            name = loc.get(n, n)
            if isinstance(name, str) and name:
                if "{" in name or "->" in name or "\n" in name:
                    key = n[6:] if n.startswith("stack-") else n
                    return pretty(key).replace("-", " ")
                if name == n and "-" in n:
                    prefix = n.split("-", 1)[0]
                    if prefix.isalpha() and prefix.islower() and not " " in n:
                        return pretty(pid).replace("-", " ")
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
    t = loc.get(key)
    if t:
        return t
    if entry.get("_raw_title"):
        return entry["_raw_title"]
    return entry["id"]

def copy_img(src, images):
    c = src.split("#", 1)[0].lstrip("/")
    cands = [c, c + ".png"]
    for base in (c, c + ".rsi"):
        folder = RES / "Textures" / base
        if folder.is_dir():
            if (folder / "icon.png").is_file():
                cands.insert(0, base + "/icon.png")
            pngs = sorted(folder.glob("*.png"))
            if pngs:
                cands.insert(0, base + "/" + pngs[0].name)
    for cand in cands:
        f = RES / "Textures" / cand
        if f.is_file():
            rel = "assets/textures/" + cand
            (OUT / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, OUT / rel)
            images.add(rel)
            return rel
    return None

def enc(pid, protos, loc, images, caption=""):
    icon = proto_icon(pid, protos, images)
    if caption:
        name = loc.get(caption, caption) if isinstance(caption, str) else caption
        if not isinstance(name, str) or not name:
            name = caption
    else:
        name = proto_name(pid, protos, loc)
    name = html.escape(str(name))
    if icon:
        return '<span class="ent"><img class="ic" src="%s" alt="">%s</span>' % (icon, name)
    return '<span class="ent">%s</span>' % name

def xml_to_html(raw, images, protos, loc):
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    t = "\n".join(l for l in raw.splitlines() if not l.lstrip().startswith("#") or re.match(r"^#{1,6}[ \t]+", l.lstrip()))
    t = re.sub(r"(?m)^[ \t]*(#{1,6})[ \t]+(.+)$", lambda m: "[head=%d]%s[/head]" % (min(len(m.group(1)), 5), m.group(2).strip()), t)
    t = re.sub(r'<icon[ ]+src="([^"]+)"[ ]*/>', r'[icon src="\1"/]', t)
    def _ge(m):
        a = m.group(1)
        em = re.search(r'Entity="([^"]+)"', a)
        cm = re.search(r'Caption="([^"]*)"', a)
        eid = em.group(1) if em else ""
        cap = cm.group(1) if cm else ""
        return "[[ENT|%s|%s]]" % (eid, cap)
    t = re.sub(r'<GuideEntityEmbed\b([^>]*)/?>', _ge, t)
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
    _lines = t.split("\n")
    _out = []
    i = 0
    while i < len(_lines):
        if _lines[i].lstrip().startswith("- "):
            _out.append("")
            _out.append("<ul>")
            while i < len(_lines) and _lines[i].lstrip().startswith("- "):
                _out.append("<li>%s</li>" % _lines[i].lstrip()[2:].strip())
                i += 1
            _out.append("</ul>")
            _out.append("")
        else:
            _out.append(_lines[i])
            i += 1
    t = "\n".join(_out)
    parts = []
    for p in re.split(r"\n[ \t]*\n", t):
        p = p.strip().replace("\n", "<br>")
        if p:
            parts.append("<p>%s</p>" % p)
    b = "\n".join(parts)
    b = re.sub(r"<p>(<h[2-6]>.*?</h[2-6]>)</p>", lambda m: m.group(1), b)
    b = re.sub(r"\[\[IMG\|([^]]+)\]\]", lambda m: '<img src="%s" alt="">' % m.group(1), b)
    b = re.sub(r"\[\[ENT\|([^|\]]+)(?:\|([^\]]*))?\]\]", lambda m: enc(m.group(1), protos, loc, images, m.group(2) or ""), b)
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
        return enc(pid, protos, loc, images, "")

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
    return '<h2>%s</h2><p class="lead">Construction graph <code>%s</code>. Rows show how one item turns into another.</p>%s' % (html.escape(pretty(g["id"])), html.escape(g["id"]), table)

def folder_path(entry):
    """Return the folder parts of the entry's XML file, in game folder order."""
    rel = (entry.get("text") or "").lstrip("/")
    if rel.startswith("_JustDecor/"):
        rel = rel[len("_JustDecor/"):]
    for pref in ("ServerInfo/Guidebook/", "ServerInfo/", "Guidebook/"):
        if rel.startswith(pref):
            rel = rel[len(pref):]
            break
    parts = rel.split("/")[:-1] if rel else []
    parts = [p for p in parts if p]
    return parts or ["Other"]

def build_tree(pages, loc):
    tree = {"folders": {}, "files": []}
    for eid, e in pages.items():
        node = tree
        for fname in folder_path(e):
            node = node["folders"].setdefault(fname, {"folders": {}, "files": []})
        node["files"].append({"id": eid, "title": title(e, loc)})
    return tree

def tree_html(node, active, active_path, depth=0):
    out = []
    pad = 14 + depth * 14
    for name in sorted(node["folders"], key=lambda s: s.lower()):
        sub = node["folders"][name]
        is_open = active is not None and depth < len(active_path) and active_path[depth] == name
        label = html.escape(name.replace("_", " ").replace("-", " "))
        out.append('<details class="fld"%s><summary style="padding-left:%dpx">%s</summary>' % (" open" if is_open else "", pad, label))
        out.append(tree_html(sub, active, active_path, depth + 1))
        out.append("</details>")
    for f in sorted(node["files"], key=lambda x: x["title"].lower()):
        cls = "kid" + (" current" if f["id"] == active else "")
        out.append('<a class="%s" style="padding-left:%dpx" href="%s.html">%s</a>' % (cls, pad + 16, f["id"], html.escape(f["title"])))
    return "".join(out)

def sidebar(pages, loc, tree, active, active_path, graphs, active_graph, active_folder):
    parts = ['<div class="menu">']
    parts.append('<div class="sec">Guidebook</div>')
    parts.append(tree_html(tree, active, active_path))
    if graphs:
        parts.append('<div class="sec">Construction</div>')
        folder = None
        for g in graphs:
            if g["folder"] != folder:
                if folder is not None:
                    parts.append("</details>")
                folder = g["folder"]
                is_open = (folder == active_folder)
                parts.append('<details class="fld"%s><summary style="padding-left:14px">%s</summary>' % (" open" if is_open else "", html.escape(pretty(folder))))
            cls = "g" + (" current" if g["key"] == active_graph else "")
            parts.append('<a class="%s" href="%s.html">%s</a>' % (cls, g["key"], html.escape(pretty(g["id"]))))
        if folder is not None:
            parts.append("</details>")
    parts.append("</div>")
    return "\n".join(parts)

CSS = """:root{--bg:#0d0f13;--panel:#151920;--panel2:#1b212b;--line:#2b3442;--txt:#cdd6e0;--dim:#8894a3;--accent:#4fc3f7;--accent2:#7fe3ff}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(circle at 50% 0,#1b2634,#0b0d11 70%);color:var(--txt);font-family:'Segoe UI',Roboto,Arial,sans-serif;font-size:15px;line-height:1.6;min-height:100vh}
.app{display:flex;max-width:1240px;margin:0 auto;min-height:100vh;background:var(--panel);border-left:1px solid var(--line);border-right:1px solid var(--line);box-shadow:0 0 40px rgba(0,0,0,.6)}
aside{width:280px;flex:0 0 280px;background:linear-gradient(180deg,#141922,#10141b);border-right:1px solid var(--line);position:sticky;top:0;height:100vh;overflow-y:auto;padding:14px 0 40px}
.logo{padding:4px 16px 14px;font-size:17px;font-weight:700;color:#fff;letter-spacing:.02em;border-bottom:1px solid var(--line);margin-bottom:8px}
.logo span{display:block;font-size:11px;color:var(--accent);text-transform:uppercase;letter-spacing:.14em}
.menu a{display:block;text-decoration:none;color:#b8c3cf;padding:7px 16px;font-size:14px;border-left:3px solid transparent}
.menu a:hover{background:#1d2531;color:#fff}
.menu a.current{background:#1f2c3b;color:var(--accent2);border-left-color:var(--accent)}
.menu a.kid{font-size:13px;padding-top:5px;padding-bottom:5px}
.menu a.g{padding:5px 16px 5px 30px;font-size:13px}
.menu details.fld{margin:0}
.menu details.fld>summary{cursor:pointer;list-style:none;padding:7px 16px 7px 14px;font-size:13px;font-weight:600;color:#dbe4ee;border-left:3px solid transparent;user-select:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.menu details.fld>summary::-webkit-details-marker{display:none}
.menu details.fld>summary::before{content:"\\25B8";display:inline-block;width:14px;font-size:10px;color:#6f7f92;transition:transform .15s}
.menu details.fld[open]>summary::before{transform:rotate(90deg);color:var(--accent)}
.menu details.fld>summary:hover{background:#1d2531;color:#fff}
.menu details.fld details.fld>summary{font-weight:500}
.menu .sec{margin:16px 16px 4px;padding-top:12px;border-top:1px solid var(--line);font-size:11px;text-transform:uppercase;letter-spacing:.12em;color:var(--accent)}
.menu .sec:first-child{margin-top:4px;padding-top:0;border-top:0}
main{flex:1;min-width:0;display:flex;flex-direction:column}
.topbar{position:sticky;top:0;z-index:20;display:flex;align-items:center;gap:12px;padding:10px 44px;background:rgba(13,15,19,.88);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);font-size:12px;color:var(--dim);text-transform:uppercase;letter-spacing:.14em;min-width:0}
.menubtn{display:inline-flex;align-items:center;justify-content:center;width:36px;height:36px;flex:0 0 36px;border:1px solid var(--line);border-radius:8px;background:var(--panel2);color:var(--accent2);font-size:18px;line-height:1;cursor:pointer;padding:0}
.menubtn:hover{background:#243043;color:#fff}
.pagetitle{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.doc{padding:10px 44px 56px;max-width:920px}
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
.backdrop{display:none}
@media(min-width:801px){body.nav-closed aside{display:none}}
@media(max-width:800px){.app{flex-direction:column}aside{position:fixed;top:0;left:0;bottom:0;height:100vh;width:min(86vw,310px);flex:none;z-index:60;transform:translateX(-105%);transition:transform .2s ease;border-right:1px solid var(--line);border-bottom:0;padding:14px 0 40px}body.nav-open aside{transform:none;box-shadow:0 0 60px rgba(0,0,0,.8)}body.nav-open .backdrop{display:block}.backdrop{position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:55}.topbar{padding:8px 14px}.doc{padding:6px 16px 56px}h2{font-size:22px}th,td{padding:7px 8px;font-size:13px}}"""

JS = """<script>
(function(){
  var btn=document.getElementById('menubtn'),bd=document.getElementById('backdrop');
  try{
    if(localStorage.getItem('navclosed')==='1') document.body.classList.add('nav-closed');
  }catch(e){}
  btn.addEventListener('click',function(){
    if(window.matchMedia('(max-width:800px)').matches){
      document.body.classList.toggle('nav-open');
    } else {
      var closed=document.body.classList.toggle('nav-closed');
      try{
        localStorage.setItem('navclosed',closed?'1':'0');
      }catch(e){}
    }
  });
  bd.addEventListener('click',function(){ document.body.classList.remove('nav-open'); });
  document.querySelectorAll('aside a').forEach(function(a){
    a.addEventListener('click',function(){ document.body.classList.remove('nav-open'); });
  });
})();
</script>"""
def render(page_title, body, nav):
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">\n"
            "<title>%s</title><style>%s</style></head>\n"
            "<body><div class=\"app\"><aside id=\"nav\"><div class=\"logo\">Panta-Rhei<span>Guidebook</span></div>%s</aside>\n"
            "<div class=\"backdrop\" id=\"backdrop\"></div>\n"
            "<main><header class=\"topbar\"><button class=\"menubtn\" id=\"menubtn\" type=\"button\" aria-label=\"Toggle menu\">&#9776;</button><span class=\"pagetitle\">%s</span></header>"
            "<article class=\"doc\">%s</article></main></div>%s</body></html>"
            % (html.escape(page_title), CSS, nav,
               html.escape(page_title), body, JS))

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
    pages = dict(entries)
    known = set()
    for e in entries.values():
        t = (e.get("text") or "").lstrip("/")
        if t:
            known.add(t)
    root_xml = RES / "ServerInfo"
    if root_xml.exists():
        for f in sorted(root_xml.rglob("*.xml")):
            rel = f.relative_to(RES).as_posix()
            if rel in known:
                continue
            pid = "file-" + re.sub(r"[^a-z0-9]+", "-", rel.lower()).strip("-")
            label = pretty(f.stem.replace("-", " ").replace("_", " "))
            pages[pid] = {"id": pid, "name": None, "_raw_title": label, "text": "/" + rel}
    # also scan _JustDecor ServerInfo for extra pages
    jd_xml = RES / "_JustDecor" / "ServerInfo"
    if jd_xml.exists():
        for f in sorted(jd_xml.rglob("*.xml")):
            rel = f.relative_to(RES).as_posix()
            if rel in known:
                continue
            pid = "file-" + re.sub(r"[^a-z0-9]+", "-", rel.lower()).strip("-")
            label = pretty(f.stem.replace("-", " ").replace("_", " "))
            pages[pid] = {"id": pid, "name": None, "_raw_title": label, "text": "/" + rel}
    images = set()
    tree = build_tree(pages, loc)
    paths = {pid: folder_path(e) for pid, e in pages.items()}
    for eid, e in pages.items():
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
        nav = sidebar(pages, loc, tree, eid, paths.get(eid, []), graphs, None, None)
        (OUT / (eid + ".html")).write_text(render(title(e, loc), body, nav), encoding="utf-8")
    for g in graphs:
        nav = sidebar(pages, loc, tree, None, [], graphs, g["key"], g["folder"])
        nav_title = "%s / %s" % (pretty(g["folder"]), pretty(g["id"]))
        try:
            gbody = graph_to_html(g, protos, loc, images)
        except Exception:
            print("Failed graph %s: %s" % (g["key"], traceback.format_exc().splitlines()[-1]))
            gbody = "<p>Graph could not be rendered.</p>"
        (OUT / (g["key"] + ".html")).write_text(render(nav_title, gbody, nav), encoding="utf-8")
    first = "NewPlayer" if "NewPlayer" in entries else next((i for i, e in entries.items() if not [x for x in entries.values() if i in (x.get("children") or [])]), None) or next(iter(entries))
    (OUT / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=%s.html"><a href="%s.html">Open wiki</a>' % (first, first),
        encoding="utf-8")
    print("Built %d pages, %d graphs, %d images, %d prototypes" % (len(pages), len(graphs), len(images), len(protos)))

if __name__ == "__main__":
    main()
