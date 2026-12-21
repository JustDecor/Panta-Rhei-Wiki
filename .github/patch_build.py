#!/usr/bin/env python3
import re
from pathlib import Path

p = Path("scripts/build.py")
s = p.read_text(encoding="utf-8")

# 1. Replace load_prototypes with parent-resolving version.
start = s.index("def load_prototypes():")
end = s.index("def proto_name(")
new_load = '''def load_prototypes():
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

'''
s = s[:start] + new_load + s[end:]

# 2. Replace proto_name.
start = s.index("def proto_name(")
end = s.index("def proto_icon(")
new_proto_name = '''def proto_name(pid, protos, loc):
    try:
        n = None
        if isinstance(pid, str) and pid in protos:
            n = protos[pid].get("name")
        if isinstance(n, str) and n:
            name = loc.get(n, n)
            if isinstance(name, str) and name:
                if "{" in name or "->" in name or "\\n" in name:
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

'''
s = s[:start] + new_proto_name + s[end:]

# 3. Replace copy_img.
start = s.index("def copy_img(")
end = s.index("def enc(")
new_copy_img = '''def copy_img(src, images):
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

'''
s = s[:start] + new_copy_img + s[end:]

# 4. Replace enc.
start = s.index("def enc(")
end = s.index("def xml_to_html(")
new_enc = '''def enc(pid, protos, loc, images, caption=""):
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

'''
s = s[:start] + new_enc + s[end:]

# 5. GuideEntityEmbed regex.
old_ge = '    t = re.sub(r\'<GuideEntityEmbed[ ]+Entity="([^"]+)"[ ]*/>\', r\'[[ENT|\\1]]\', t)\n'
new_ge = ('    def _ge(m):\n'
          '        a = m.group(1)\n'
          '        em = re.search(r\'Entity="([^"]+)"\', a)\n'
          '        cm = re.search(r\'Caption="([^"]*)"\', a)\n'
          '        eid = em.group(1) if em else ""\n'
          '        cap = cm.group(1) if cm else ""\n'
          '        return "[[ENT|%s|%s]]" % (eid, cap)\n'
          '    t = re.sub(r\'<GuideEntityEmbed\\b([^>]*)/?>\', _ge, t)\n')
assert old_ge in s, "GuideEntityEmbed regex not found"
s = s.replace(old_ge, new_ge, 1)

# 6. ENT replacement regex in xml_to_html.
old_ent = '    b = re.sub(r"\\[\\[ENT\\|([^]]+)\\]\\]", lambda m: enc(m.group(1), protos, loc, images), b)\n'
new_ent = '    b = re.sub(r"\\[\\[ENT\\|([^|\\]]+)(?:\\|([^\\]]*))?\\]\\]", lambda m: enc(m.group(1), protos, loc, images, m.group(2) or ""), b)\n'
assert old_ent in s, "ENT replacement not found"
s = s.replace(old_ent, new_ent, 1)

# 7. graph_to_html enc call.
old_g = '        return enc(pid, protos, loc, images)\n'
new_g = '        return enc(pid, protos, loc, images, "")\n'
assert old_g in s, "graph enc call not found"
s = s.replace(old_g, new_g, 1)

# 8. Insert bullet list conversion before paragraph split.
old_parts = '    parts = []\n    for p in re.split(r"\\n[ \\t]*\\n", t):\n'
new_parts = ('    _lines = t.split("\\n")\n'
             '    _out = []\n'
             '    i = 0\n'
             '    while i < len(_lines):\n'
             '        if _lines[i].lstrip().startswith("- "):\n'
             '            _out.append("")\n'
             '            _out.append("<ul>")\n'
             '            while i < len(_lines) and _lines[i].lstrip().startswith("- "):\n'
             '                _out.append("<li>%s</li>" % _lines[i].lstrip()[2:].strip())\n'
             '                i += 1\n'
             '            _out.append("</ul>")\n'
             '            _out.append("")\n'
             '        else:\n'
             '            _out.append(_lines[i])\n'
             '            i += 1\n'
             '    t = "\\n".join(_out)\n'
             '    parts = []\n'
             '    for p in re.split(r"\\n[ \\t]*\\n", t):\n')
assert old_parts in s, "paragraph split not found"
s = s.replace(old_parts, new_parts, 1)

p.write_text(s, encoding="utf-8")
print("patched build.py")
