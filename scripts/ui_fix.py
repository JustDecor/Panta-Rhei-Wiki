#!/usr/bin/env python3
"""Post-build fixes for the wiki.

1. Render <GuideReagentGroupEmbed> and <GuideReagentEmbed> tags from the
game guidebook XML, like the in-game guidebook does.
2. Make sidebar folder rows expand/collapse on click instead of navigating
away and closing the panel. Add an Overview link for the folder page.
3. Keep the NewPlayer root at the top of the sidebar tree.

Usage: python scripts/ui_fix.py <game-repo-dir> <site-dir>
"""
import html
import re
import sys
from pathlib import Path

import yaml

GAME = Path(sys.argv[1] if len(sys.argv) > 1 else "_game")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "site")
PROTO = GAME / "Resources" / "Prototypes"
RES = GAME / "Resources"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as B


RAW_REAGENTS = {}
REAGENTS = {}
REACTIONS = []
GASES = []


def load_chemistry():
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
                if t == "reagent" and isinstance(d.get("id"), str):
                    rid = d["id"]
                    if rid in RAW_REAGENTS:
                        merged = dict(RAW_REAGENTS[rid])
                        merged.update(d)
                        RAW_REAGENTS[rid] = merged
                    else:
                        RAW_REAGENTS[rid] = d
                elif t == "reaction" and isinstance(d.get("reactants"), dict):
                    REACTIONS.append(d)
                elif t == "gas" and isinstance(d.get("id"), str) and d.get("reagent"):
                    GASES.append(d)
            except Exception:
                continue
    for rid in list(RAW_REAGENTS):
        resolved(rid, set())


def resolved(rid, stack):
    if rid in REAGENTS:
        return REAGENTS[rid]
    raw = RAW_REAGENTS.get(rid)
    if not raw or rid in stack:
        return {}
    stack = stack | {rid}
    d = {}
    parents = raw.get("parent")
    if isinstance(parents, str):
        parents = [parents]
    if isinstance(parents, list):
        for p in reversed(parents):
            if isinstance(p, str):
                pd = dict(resolved(p, stack))
                pd.pop("abstract", None)
                d.update(pd)
    d.update(raw)
    REAGENTS[rid] = d
    return d


def loc_text(loc, key):
    if isinstance(key, str):
        v = loc.get(key)
        if v:
            return re.sub(r"\s+", " ", v).strip()
    return ""


def reagent_name(rid, loc):
    r = REAGENTS.get(rid)
    n = ""
    if r:
        n = loc_text(loc, r.get("name"))
    if not n:
        n = B.pretty(str(rid)).replace("-", " ")
    return n[:1].upper() + n[1:]


def fmt_num(v):
    try:
        f = float(v)
    except Exception:
        return str(v)
    if f == int(f):
        return str(int(f))
    return ("%.2f" % f).rstrip("0").rstrip(".")


def chem_amt(v):
    if isinstance(v, dict):
        return fmt_num(v.get("amount", 1)), bool(v.get("catalyst"))
    if v is None:
        return "1", False
    return fmt_num(v), False


def chem_side(items, loc):
    out = []
    for rid, amt, cat in items:
        nm = html.escape(reagent_name(rid, loc))
        suffix = " (catalyst)" if cat else ""
        out.append('<span class="rx-r"><b>%s</b> [%s]%s</span>' % (nm, html.escape(amt), suffix))
    return "".join(out)


def chem_row(reaction, loc):
    reactants = []
    for k, v in (reaction.get("reactants") or {}).items():
        if isinstance(k, str):
            amt, cat = chem_amt(v)
            reactants.append((k, amt, cat))
    products = []
    for k, v in (reaction.get("products") or {}).items():
        if isinstance(k, str):
            amt, _ = chem_amt(v)
            products.append((k, amt, False))
    for k, amt, cat in reactants:
        if cat:
            products.append((k, amt, False))

    def amt_key(x):
        try:
            return float(x[1])
        except Exception:
            return 0.0

    products.sort(key=amt_key, reverse=True)
    mn = reaction.get("minTemp")
    mx = reaction.get("maxTemp")
    cond = ""
    if mn is not None and mx is not None:
        cond = "between %s K and %s K" % (fmt_num(mn), fmt_num(mx))
    elif mn is not None:
        cond = "above %s K" % fmt_num(mn)
    elif mx is not None:
        cond = "below %s K" % fmt_num(mx)
    mid = "Mixes" + ("<br><span>%s</span>" % html.escape(cond) if cond else "")
    return ('<div class="rx-row"><div class="rx-side">%s</div>'
            '<div class="rx-mid">%s</div>'
            '<div class="rx-side">%s</div></div>'
            % (chem_side(reactants, loc) or "&#8212;", mid, chem_side(products, loc) or "&#8212;"))


def reagent_color(r):
    c = str((r or {}).get("color") or "").strip()
    if re.match(r"^#[0-9a-fA-F]{6}$", c):
        return c
    if re.match(r"^#[0-9a-fA-F]{3}$", c):
        return "#" + "".join(ch * 2 for ch in c[1:])
    return "#7f7f7f"


def reagent_card(rid, loc):
    r = REAGENTS.get(rid)
    if r is None or r.get("abstract"):
        return ""
    name = reagent_name(rid, loc)
    color = reagent_color(r)
    h = color.lstrip("#")
    rr, gg, bb = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    txt = "#000000" if (0.2126 * rr + 0.7152 * gg + 0.0722 * bb) > 0.5 else "#ffffff"
    parts = ['<div class="rx-card" id="reagent-%s">' % html.escape(rid)]
    parts.append('<div class="rx-h" style="background:%s;color:%s">%s</div>' % (color, txt, html.escape(name)))
    parts.append('<div class="rx-b">')
    prods = [x for x in REACTIONS if isinstance(x.get("products"), dict) and rid in x.get("products")]
    rec = [x for x in prods if not x.get("source")]
    src = [x for x in prods if x.get("source")]
    rec.sort(key=lambda x: (int(x.get("priority") or 0), len(x.get("products") or {})))
    src.sort(key=lambda x: str(x.get("id") or ""))
    if rec:
        parts.append('<div class="rx-sec">Recipe</div>')
        for x in rec:
            parts.append(chem_row(x, loc))
    gas_names = []
    for g in GASES:
        if g.get("reagent") == rid:
            gn = loc_text(loc, g.get("name")) or B.pretty(str(g.get("id") or ""))
            gas_names.append(gn)
    if src or gas_names:
        parts.append('<div class="rx-sec">Sources</div>')
        for gn in sorted(set(gas_names)):
            parts.append('<div class="rx-row"><div class="rx-side"><span class="rx-r"><b>%s</b> (gas) [1]</span></div></div>' % html.escape(gn))
        for x in src:
            parts.append(chem_row(x, loc))
    desc = loc_text(loc, r.get("desc"))
    phys = loc_text(loc, r.get("physicalDesc"))
    if desc:
        parts.append('<p class="rx-desc">%s</p>' % html.escape(desc))
    if phys:
        parts.append('<p class="rx-phys">Seems to be %s.</p>' % html.escape(phys))
    parts.append('</div></div>')
    return "".join(parts)


def reagent_group_html(group, loc):
    want = str(group).strip().lower()
    ids = []
    for rid, r in REAGENTS.items():
        if r.get("abstract"):
            continue
        g = str(r.get("group") or "Unknown").strip().lower()
        if g == want or (want in ("other", "unknown") and g in ("other", "unknown")):
            ids.append(rid)
    if not ids:
        return ""
    ids.sort(key=lambda x: reagent_name(x, loc).lower())
    return '<div class="rx-list">%s</div>' % "".join(reagent_card(x, loc) for x in ids)


EXTRA_CSS = """<style>/* wiki-fixes */
.menu a.self{font-style:italic}
.rx-list{display:flex;flex-direction:column;gap:10px;margin:14px 0}
.rx-card{border:1px solid #777;background:var(--row-odd,#1b1c20);border-radius:2px;overflow:hidden}
.rx-h{padding:4px 8px;text-align:center;font-weight:700;font-size:14px;line-height:1.35}
.rx-b{padding:8px 10px 10px}
.rx-sec{font-weight:700;font-size:13px;color:#fff;margin:6px 0 2px}
.rx-row{display:flex;align-items:center;justify-content:center;gap:6px;padding:5px 0;border-bottom:1px solid var(--line,#3b3e56);font-size:13px;line-height:1.4}
.rx-row:last-child{border-bottom:0}
.rx-side{flex:1 1 0;text-align:center;min-width:0;overflow-wrap:anywhere}
.rx-mid{flex:0 0 auto;text-align:center;color:#c9cbd6;font-size:12px;padding:0 4px;min-width:52px}
.rx-r{display:block}
.rx-r b{color:#fff}
.rx-desc{margin:8px 0 0;font-size:13px}
.rx-phys{font-style:italic;color:#b8bac6;font-size:13px;margin:4px 0 0}
@media(max-width:800px){.rx-row{font-size:12px;gap:4px}.rx-mid{min-width:44px;font-size:11px}}
</style>"""

EXTRA_JS = """<script>/* wiki-fix-nav */
(function(){
  document.querySelectorAll('aside details.fld').forEach(function(d){
    var sum=d.querySelector(':scope>summary');
    if(!sum) return;
    var a=sum.querySelector(':scope>a.pl');
    if(!a) return;
    var href=a.getAttribute('href');
    var ov=document.createElement('a');
    ov.className='kid self'+(a.classList.contains('current')?' current':'');
    ov.href=href;
    ov.textContent='Overview';
    var pad=parseInt(window.getComputedStyle(sum).paddingLeft,10)||14;
    ov.style.paddingLeft=(pad+16)+'px';
    d.insertBefore(ov, sum.nextSibling);
    a.addEventListener('click',function(e){
      e.preventDefault();
      e.stopImmediatePropagation();
      d.open=!d.open;
    },true);
  });
  var menu=document.querySelector('aside .menu');
  if(menu){
    var top=menu.querySelectorAll(':scope>a.kid,:scope>details.fld');
    var nw=null;
    top.forEach(function(el){
      if(!nw && el.querySelector('a[href="NewPlayer.html"]')) nw=el;
    });
    var sec=menu.querySelector(':scope>.sec');
    if(nw && sec && sec.nextElementSibling!==nw) menu.insertBefore(nw, sec.nextElementSibling);
  }
})();
</script>"""


def load_entries():
    entries = {}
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


def main():
    loc = B.load_locale()
    load_chemistry()
    entries = load_entries()
    protos = B.load_prototypes()
    print("Reagents: %d, reactions: %d" % (len(REAGENTS), len(REACTIONS)))
    patched = 0
    for eid, e in entries.items():
        t = (e.get("text") or "").lstrip("/")
        xf = RES / t
        if not t or not xf.is_file():
            continue
        raw = xf.read_text(encoding="utf-8", errors="ignore")
        if "GuideReagent" not in raw:
            continue
        page = OUT / (eid + ".html")
        if not page.is_file():
            continue
        raw = re.sub(r'<GuideReagentGroupEmbed\s+Group="([^"]+)"\s*/?>', r'\n\n@@@RG:\1@@@\n\n', raw)
        raw = re.sub(r'<GuideReagentEmbed\s+Reagent="([^"]+)"\s*/?>', r'\n\n@@@RX:\1@@@\n\n', raw)
        images = set()
        try:
            body = B.xml_to_html(raw, images, protos, loc)
        except Exception as exc:
            print("Reagent page failed %s: %s" % (eid, exc))
            continue
        body = re.sub(r'(?:<p>)?@@@RG:([^@]+)@@@(?:</p>)?', lambda m: reagent_group_html(m.group(1), loc), body)
        body = re.sub(r'(?:<p>)?@@@RX:([^@]+)@@@(?:</p>)?', lambda m: reagent_card(m.group(1), loc), body)
        body = body.replace("<p></p>", "")
        s = page.read_text(encoding="utf-8", errors="ignore")
        start = s.find('<article class="doc">')
        end = s.find('</article>', start)
        if start < 0 or end < 0:
            continue
        start += len('<article class="doc">')
        s = s[:start] + "\n" + body + "\n" + s[end:]
        page.write_text(s, encoding="utf-8")
        patched += 1
    print("Reagent pages rebuilt: %d" % patched)
    n = 0
    for f in sorted(OUT.glob("*.html")):
        if f.stem == "index":
            continue
        s = f.read_text(encoding="utf-8", errors="ignore")
        if "id=\"nav\"" not in s:
            continue
        if "/* wiki-fixes */" not in s:
            s = s.replace("</head>", EXTRA_CSS + "</head>", 1)
        if "/* wiki-fix-nav */" not in s:
            s = s.replace("</body>", EXTRA_JS + "</body>", 1)
        f.write_text(s, encoding="utf-8")
        n += 1
    print("UI scripts added to %d pages" % n)


if __name__ == "__main__":
    main()
