from pathlib import Path

p = Path("scripts/ui_fix.py")
s = p.read_text(encoding="utf-8")


def rep(old, new):
    global s
    c = s.count(old)
    assert c == 1, "anchor count %d for %r" % (c, old[:70])
    s = s.replace(old, new)


rep("import subprocess\n", "import shutil\nimport subprocess\n")

rep("GASES = []\n", """GASES = []
MICROWAVE_RECIPES = []
TECHNOLOGIES = {}
DISCIPLINES = {}
LATHE_RECIPES = {}
SILICON_LAWS = {}
LAWSETS = {}
""")

rep("def load_chemistry():\n", r'''def load_guide_embeds():
    for p in sorted(PROTO.rglob("*.yml")):
        try:
            docs = yaml.load(p.read_text(encoding="utf-8", errors="ignore"), Loader=B.GraphLoader) or []
        except Exception:
            continue
        if not isinstance(docs, list):
            continue
        for d in docs:
            if not isinstance(d, dict):
                continue
            t = d.get("type")
            try:
                if t == "microwaveMealRecipe" and isinstance(d.get("result"), str):
                    MICROWAVE_RECIPES.append(d)
                elif t == "technology" and isinstance(d.get("id"), str):
                    TECHNOLOGIES[d["id"]] = d
                elif t == "techDiscipline" and isinstance(d.get("id"), str):
                    DISCIPLINES[d["id"]] = d
                elif t == "latheRecipe" and isinstance(d.get("id"), str):
                    LATHE_RECIPES[d["id"]] = d
                elif t == "siliconLaw" and isinstance(d.get("id"), str):
                    SILICON_LAWS[d["id"]] = d
                elif t == "siliconLawset" and isinstance(d.get("id"), str):
                    LAWSETS[d["id"]] = d
            except Exception:
                continue


def load_chemistry():
''')

rep("def game_commit():\n", r'''def html_color(c, default="#4fc3f7"):
    s = str(c or "").strip()
    if re.match(r"^#[0-9a-fA-F]{3,8}$", s):
        return s
    return default


def microwave_card(r, protos, loc):
    rid = str(r.get("id") or "")
    result = str(r.get("result") or "")
    name = html.escape(B.proto_name(result, protos, loc))
    parts = ['<div class="rx-card mw-card" id="recipe-%s">' % html.escape(rid)]
    parts.append('<div class="rx-h mw-h">%s</div>' % name)
    parts.append('<div class="rx-b"><div class="mw-grid"><div class="mw-col">')
    ing = []
    for k, v in (r.get("reagents") or {}).items():
        if isinstance(k, str):
            ing.append('<div class="mw-ing"><b>%s</b> &times; %s</div>' % (html.escape(reagent_name(k, loc)), html.escape(fmt_num(v))))
    for k, v in (r.get("stacks") or {}).items():
        if isinstance(k, str):
            ing.append('<div class="mw-ing"><b>%s</b> &times; %s</div>' % (html.escape(B.proto_name(k, protos, loc)), html.escape(fmt_num(v))))
    for k, v in (r.get("solids") or {}).items():
        if isinstance(k, str):
            ing.append('<div class="mw-ing"><b>%s</b> &times; %s</div>' % (html.escape(B.proto_name(k, protos, loc)), html.escape(fmt_num(v))))
    parts.append('<div class="rx-sec">Ingredients</div>%s' % ("".join(ing) or "&#8212;"))
    parts.append('</div><div class="mw-col">')
    parts.append('<div class="rx-sec">Cook time</div><div class="mw-ing">%s s</div>' % html.escape(fmt_num(r.get("time", 5))))
    parts.append('</div></div></div></div>')
    return "".join(parts)


def microwave_group_html(group, protos, loc):
    want = str(group).strip().lower()
    recs = [r for r in MICROWAVE_RECIPES if str(r.get("group") or "Other").strip().lower() == want]
    if not recs:
        return ""
    recs.sort(key=lambda r: B.proto_name(str(r.get("result") or ""), protos, loc).lower())
    return '<div class="rx-list mw-list">%s</div>' % "".join(microwave_card(r, protos, loc) for r in recs)


def tech_icon_html(t):
    ic = t.get("icon")
    if not isinstance(ic, dict):
        return ""
    sp = ic.get("sprite")
    st = str(ic.get("state") or "icon")
    if not isinstance(sp, str) or not sp:
        return ""
    rel = sp.lstrip("/")
    f = RES / "Textures" / rel / (st + ".png")
    if not f.is_file():
        return ""
    out_rel = "assets/sprites/" + rel + "/" + st + ".png"
    target = OUT / out_rel
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copyfile(f, target)
    except Exception:
        return ""
    return '<img class="ic tech-ic" src="%s" alt="">' % out_rel


def tech_card(t, protos, loc):
    tid = str(t.get("id") or "")
    nm = loc_text(loc, t.get("name")) or B.pretty(tid)
    d = DISCIPLINES.get(str(t.get("discipline") or "")) or {}
    color = html_color(d.get("color"))
    parts = ['<div class="rx-card tech-card" id="tech-%s">' % html.escape(tid)]
    parts.append('<div class="rx-h tech-h" style="background:%s">%s%s</div>' % (color, html.escape(nm), tech_icon_html(t)))
    parts.append('<div class="rx-b">')
    meta = ["Tier %s" % html.escape(fmt_num(t.get("tier", 0))), "Cost %s" % html.escape(fmt_num(t.get("cost", 0)))]
    parts.append('<div class="tech-meta">%s</div>' % " &middot; ".join(meta))
    prereqs = [x for x in (t.get("technologyPrerequisites") or []) if isinstance(x, str)]
    if prereqs:
        pn = [loc_text(loc, (TECHNOLOGIES.get(x) or {}).get("name")) or B.pretty(x) for x in prereqs]
        parts.append('<div class="tech-sec">Prerequisites</div><div class="tech-list">%s</div>' % "".join('<div>%s</div>' % html.escape(x) for x in pn))
    unlocks = []
    for x in (t.get("recipeUnlocks") or []):
        if not isinstance(x, str):
            continue
        lr = LATHE_RECIPES.get(x) or {}
        rn = loc_text(loc, lr.get("name"))
        if not rn:
            res = lr.get("result")
            if isinstance(res, str) and res:
                rn = B.proto_name(res, protos, loc)
            else:
                rn = B.pretty(x)
        unlocks.append(rn)
    for g in (t.get("genericUnlocks") or []):
        if isinstance(g, dict):
            desc = loc_text(loc, g.get("unlockDescription"))
            if desc:
                unlocks.append(desc)
    if unlocks:
        parts.append('<div class="tech-sec">Unlocks</div><div class="tech-list">%s</div>' % "".join('<div>%s</div>' % html.escape(x) for x in unlocks))
    parts.append('</div></div>')
    return "".join(parts)


def tech_discipline_html(discipline, protos, loc):
    want = str(discipline).strip().lower()
    techs = [t for t in TECHNOLOGIES.values() if str(t.get("discipline") or "").strip().lower() == want]
    if not techs:
        return ""

    def key(t):
        try:
            tier = int(t.get("tier") or 0)
        except Exception:
            tier = 0
        return (tier, (loc_text(loc, t.get("name")) or str(t.get("id") or "")).lower())

    techs.sort(key=key)
    return '<div class="rx-list tech-cards">%s</div>' % "".join(tech_card(t, protos, loc) for t in techs)


def lawset_card(ls, loc):
    lid = str(ls.get("id") or "")
    nm = loc_text(loc, ls.get("name")) or B.pretty(lid)
    parts = ['<div class="rx-card law-card" id="lawset-%s">' % html.escape(lid)]
    parts.append('<div class="rx-h law-h">%s</div>' % html.escape(nm))
    parts.append('<div class="rx-b">')
    for i, law_id in enumerate([x for x in (ls.get("laws") or []) if isinstance(x, str)], 1):
        law = SILICON_LAWS.get(law_id) or {}
        text = loc_text(loc, law.get("lawString")) or B.pretty(law_id)
        parts.append('<div class="law-item"><span class="law-n">%d.</span> %s</div>' % (i, html.escape(text)))
    parts.append('</div></div>')
    return "".join(parts)


def lawset_list_html(loc):
    if not LAWSETS:
        return ""
    items = [LAWSETS[k] for k in sorted(LAWSETS)]
    return '<div class="rx-list law-cards">%s</div>' % "".join(lawset_card(x, loc) for x in items)


def game_commit():
''')

rep("    load_chemistry()\n", "    load_chemistry()\n    load_guide_embeds()\n")

rep("    patched = 0\n", """    print("Embeds: microwave recipes %d, technologies %d, lawsets %d" % (
        len(MICROWAVE_RECIPES), len(TECHNOLOGIES), len(LAWSETS)))
    patched = 0
""")

rep('        if "GuideReagent" not in raw:\n            continue\n', '        if not any(t in raw for t in ("GuideReagent", "GuideMicrowaveGroupEmbed", "GuideTechDisciplineEmbed", "GuideLawsetListEmbed")):\n            continue\n')

rep("        images = set()\n", r'''        raw = re.sub(r'<GuideMicrowaveGroupEmbed\s+Group="([^"]+)"\s*/?>', r'\n\n@@@MW:\1@@@\n\n', raw)
        raw = re.sub(r'<GuideTechDisciplineEmbed\s+Discipline="([^"]+)"\s*/?>', r'\n\n@@@TD:\1@@@\n\n', raw)
        raw = re.sub(r'<GuideLawsetListEmbed\s*/?>', r'\n\n@@@LL@@@\n\n', raw)
        images = set()
''')

rep("        body = re.sub(r'(?:<p>)?@@@RX:([^@]+)@@@(?:</p>)?', lambda m: reagent_card(m.group(1), loc), body)\n", r'''        body = re.sub(r'(?:<p>)?@@@RX:([^@]+)@@@(?:</p>)?', lambda m: reagent_card(m.group(1), loc), body)
        body = re.sub(r'(?:<p>)?@@@MW:([^@]+)@@@(?:</p>)?', lambda m: microwave_group_html(m.group(1), protos, loc), body)
        body = re.sub(r'(?:<p>)?@@@TD:([^@]+)@@@(?:</p>)?', lambda m: tech_discipline_html(m.group(1), protos, loc), body)
        body = re.sub(r'(?:<p>)?@@@LL@@@(?:</p>)?', lambda m: lawset_list_html(loc), body)
''')

rep(".rx-phys{font-style:italic;color:#b8bac6;font-size:13px;margin:4px 0 0}\n", """.rx-phys{font-style:italic;color:#b8bac6;font-size:13px;margin:4px 0 0}
.mw-grid{display:flex;gap:12px;flex-wrap:wrap}
.mw-col{flex:1 1 150px;min-width:0}
.mw-ing{font-size:13px;padding:2px 0;overflow-wrap:anywhere}
.tech-h{display:flex;align-items:center;justify-content:center;gap:8px;color:#fff}
.tech-ic{width:32px;height:32px;object-fit:contain;background:rgba(0,0,0,.25);border-radius:4px;padding:2px}
.tech-meta{font-size:12px;color:#c9cbd6;margin:0 0 6px}
.tech-sec{font-weight:700;font-size:12px;color:#fff;margin:6px 0 2px;text-transform:uppercase;letter-spacing:.06em}
.tech-list{font-size:13px;line-height:1.45}
.tech-list>div{padding:1px 0}
.law-h{background:#16168c;color:#fff}
.law-item{font-size:13px;line-height:1.45;padding:4px 0;border-bottom:1px solid var(--line,#3b3e56)}
.law-item:last-child{border-bottom:0}
.law-n{color:#8fc7ff;font-weight:700;margin-right:4px}
""")

p.write_text(s, encoding="utf-8")
print("patched ui_fix.py ok")
