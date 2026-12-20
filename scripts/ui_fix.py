#!/usr/bin/env python3
"""Post-build fixes for the wiki.

1. Render <GuideReagentGroupEmbed> and <GuideReagentEmbed> tags from the
game guidebook XML, like the in-game guidebook does.
2. Make sidebar folder rows expand/collapse on click instead of navigating
away and closing the panel. Add an Overview link for the folder page.
3. Keep the NewPlayer root at the top of the sidebar tree.
4. Add a footer with the wiki build date and the game commit date and number.
5. Add a contents list to long pages (3 or more headings).
6. Highlight the sidebar search word on the opened page.
7. Add an in-page filter box to pages marked filterEnabled in the game,
and highlight matches there. The game uses the same flag for its search.

Usage: python scripts/ui_fix.py <game-repo-dir> <site-dir>
"""
import datetime
import html
import json
import re
import shutil
import subprocess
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
MICROWAVE_RECIPES = []
TECHNOLOGIES = {}
DISCIPLINES = {}
LATHE_RECIPES = {}
SILICON_LAWS = {}
LAWSETS = {}


def load_guide_embeds():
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


def html_color(c, default="#4fc3f7"):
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
    try:
        out = subprocess.check_output(
            ["git", "-C", str(GAME), "log", "-1", "--format=%h%n%cs"],
            stderr=subprocess.DEVNULL, text=True).strip().splitlines()
        sha = out[0].strip() if out else ""
        date = out[1].strip() if len(out) > 1 else ""
        return sha, date
    except Exception:
        return "", ""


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
.pgfilter{display:flex;align-items:center;gap:8px;margin:0 0 12px}
.pgfilter input{flex:1 1 auto;min-width:0;padding:6px 9px;border:1px solid var(--line);border-radius:2px;background:var(--row-even);color:#fff;font-family:'Noto Sans',sans-serif;font-size:13px;outline:none}
.pgfilter input:focus{border-color:var(--accent)}
.pgfilter input::placeholder{color:#808080}
#pgcount{font-size:12px;color:var(--dim);white-space:nowrap}
mark.hl{background:#e8c35a;color:#111;border-radius:1px;padding:0 1px}
.toc{border:1px solid var(--line);background:var(--row-odd);border-radius:2px;padding:8px 12px;margin:8px 0 14px;font-size:13px}
.toc-t{font-weight:700;color:var(--accent);margin-bottom:4px;font-size:11px;text-transform:uppercase;letter-spacing:.08em}
.toc a{display:block;color:#8fc7ff;text-decoration:none;padding:2px 0}
.toc a.toc-h3{padding-left:14px;font-size:12px;color:#a9c9e8}
.toc a:hover{color:#fff;text-decoration:underline}
.wiki-foot{margin-top:28px;padding-top:10px;border-top:1px solid var(--line);font-size:12px;color:var(--dim)}
.wiki-foot code{font-size:12px;padding:0 4px}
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
(function(){
  var art=document.querySelector('article.doc');
  if(!art) return;
  function tokens(q){return q.toLowerCase().split(/\s+/).filter(function(t){return t.length>0;});}
  function esc(s){return s.replace(/[.*+?^${}()|[\\]\\\\]/g,'\\\\$&');}
  function clearMarks(root){
    var ms=root.querySelectorAll('mark.hl');
    for(var i=0;i<ms.length;i++){
      var m=ms[i], p=m.parentNode;
      p.replaceChild(document.createTextNode(m.textContent),m);
      p.normalize();
    }
  }
  function markIn(el, toks){
    if(!toks.length) return null;
    var rx=new RegExp(toks.map(esc).join('|'),'gi');
    var walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT,{acceptNode:function(n){
      if(!n.nodeValue || !n.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
      var p=n.parentNode; if(!p) return NodeFilter.FILTER_REJECT;
      if(p.closest && p.closest('script,style,.toc,.pgfilter,.wiki-foot,mark')) return NodeFilter.FILTER_REJECT;
      return NodeFilter.FILTER_ACCEPT;
    }});
    var nodes=[]; while(walker.nextNode()) nodes.push(walker.currentNode);
    var first=null;
    nodes.forEach(function(n){
      var text=n.nodeValue; rx.lastIndex=0;
      if(!rx.test(text)) return;
      rx.lastIndex=0;
      var frag=document.createDocumentFragment(), last=0, m;
      while((m=rx.exec(text))){
        if(m.index>last) frag.appendChild(document.createTextNode(text.slice(last,m.index)));
        var mk=document.createElement('mark'); mk.className='hl'; mk.textContent=m[0];
        frag.appendChild(mk); if(!first) first=mk;
        last=m.index+m[0].length;
      }
      if(last<text.length) frag.appendChild(document.createTextNode(text.slice(last)));
      n.parentNode.replaceChild(frag,n);
    });
    return first;
  }
  function reveal(el){
    if(!el) return;
    try{ el.scrollIntoView({block:'center'}); }catch(e){ el.scrollIntoView(); }
  }
  var hs=[].slice.call(art.querySelectorAll('h2,h3')).filter(function(h){
    return !h.closest('.rx-card') && !h.closest('.toc');
  });
  if(hs.length>=3){
    var toc=document.createElement('nav'); toc.className='toc'; toc.setAttribute('aria-label','Contents');
    var tt=document.createElement('div'); tt.className='toc-t'; tt.textContent='Contents'; toc.appendChild(tt);
    hs.forEach(function(h,i){
      if(!h.id) h.id='sec-'+i;
      var a=document.createElement('a'); a.href='#'+h.id; a.textContent=h.textContent;
      if(h.tagName==='H3') a.className='toc-h3';
      toc.appendChild(a);
    });
    var pf=art.querySelector('.pgfilter');
    if(pf && pf.parentNode===art && pf.nextSibling) art.insertBefore(toc, pf.nextSibling);
    else art.insertBefore(toc, art.firstChild);
  }
  var inp=document.getElementById('navsearch');
  if(inp){
    var saved=''; try{saved=sessionStorage.getItem('wikiq')||'';}catch(e){}
    if(saved && !inp.value){ inp.value=saved; inp.dispatchEvent(new Event('input')); }
    inp.addEventListener('input',function(){
      try{ if(inp.value.trim()) sessionStorage.setItem('wikiq',inp.value.trim()); else sessionStorage.removeItem('wikiq'); }catch(e){}
    });
    if(inp.value.trim()){
      clearMarks(art);
      var first=markIn(art, tokens(inp.value.trim()));
      if(first) reveal(first);
    }
  }
  var pg=document.getElementById('pgq');
  if(pg){
    var items=[];
    art.querySelectorAll('.rx-card, tbody tr').forEach(function(el){
      if(!el.closest('.toc')) items.push(el);
    });
    art.querySelectorAll(':scope>p, :scope>ul>li, :scope>ol>li, :scope>blockquote').forEach(function(el){
      if(!el.closest('.rx-card')) items.push(el);
    });
    if(!items.length){ pg.parentNode.style.display='none'; return; }
    var filterHeads=function(active){
      var hs=[].slice.call(art.querySelectorAll('h2,h3')).filter(function(h){ return !h.closest('.toc') && !h.closest('.rx-card'); });
      if(!active){ hs.forEach(function(h){ h.style.display=''; }); return; }
      hs.forEach(function(h,i){
        var next=hs[i+1]||null, has=false;
        items.forEach(function(el){
          if(el.style.display==='none') return;
          if(!(h.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING)) return;
          if(next && (next.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING)) return;
          has=true;
        });
        h.style.display=has?'':'none';
      });
    };
    var count=document.getElementById('pgcount');
    var apply=function(scroll){
      var q=pg.value.trim().toLowerCase();
      var toks=tokens(q);
      clearMarks(art);
      if(!toks.length){
        items.forEach(function(el){ el.style.display=''; });
        art.querySelectorAll('.rx-list').forEach(function(l){ l.style.display=''; });
        art.querySelectorAll('table').forEach(function(t){ t.style.display=''; });
        filterHeads(false);
        if(count) count.textContent='';
        return;
      }
      var shown=0, first=null;
      items.forEach(function(el){
        var t=(el.textContent||'').toLowerCase();
        var ok=toks.every(function(k){ return t.indexOf(k)>=0; });
        el.style.display=ok?'':'none';
        if(ok){ shown++; var fm=markIn(el,toks); if(fm && !first) first=fm; }
      });
      art.querySelectorAll('.rx-list').forEach(function(l){
        var any=false;
        [].forEach.call(l.children,function(c){ if(c.style.display!=='none') any=true; });
        l.style.display=any?'':'none';
      });
      art.querySelectorAll('table').forEach(function(tb){
        var rows=tb.querySelectorAll('tbody tr'); if(!rows.length) return;
        var any=false;
        [].forEach.call(rows,function(r){ if(r.style.display!=='none') any=true; });
        tb.style.display=any?'':'none';
      });
      filterHeads(true);
      if(count) count.textContent=shown+(shown===1?' match':' matches');
      if(scroll && first) reveal(first);
    };
    pg.addEventListener('input',function(){ apply(false); });
    pg.addEventListener('keydown',function(e){ if(e.key==='Enter'){ e.preventDefault(); apply(true); } });
  }
})();
</script>"""

FILTER_HTML = ('<div class="pgfilter"><input id="pgq" type="search" '
               'placeholder="Search this page..." aria-label="Search this page" autocomplete="off">'
               '<span id="pgcount"></span></div>')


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



def build_search_index():
    pages = {}
    for f in sorted(OUT.glob("*.html")):
        if f.stem == "index":
            continue
        s = f.read_text(encoding="utf-8", errors="ignore")
        start = s.find('<article class="doc">')
        end = s.find('</article>', start)
        if start < 0 or end < 0:
            continue
        body = s[start:end]
        body = re.sub(r'<(script|style|nav|footer)\b[^>]*>.*?</\1>', ' ', body, flags=re.I | re.S)
        body = re.sub(r'<div class="pgfilter">.*?</div>', ' ', body, flags=re.I | re.S)
        body = re.sub(r'<[^>]+>', ' ', body)
        body = html.unescape(body)
        body = re.sub(r'\s+', ' ', body).strip()
        mt = re.search(r'<title>(.*?)</title>', s, flags=re.I | re.S)
        title = html.unescape(re.sub(r'<[^>]+>', ' ', mt.group(1))) if mt else f.stem
        title = re.sub(r'\s+', ' ', title).strip()
        pages[f.name] = (title + " " + body).strip().lower()
    js = "window.WIKI_INDEX=" + json.dumps(pages, ensure_ascii=False, separators=(",", ":")) + ";"
    (OUT / "search-index.js").write_text(js, encoding="utf-8")
    print("Search index: %d pages" % len(pages))


def main():
    loc = B.load_locale()
    load_chemistry()
    load_guide_embeds()
    entries = load_entries()
    protos = B.load_prototypes()
    filter_ids = {eid for eid, e in entries.items() if e.get("filterEnabled")}
    sha, gdate = game_commit()
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    bits = ["Wiki updated: %s" % today]
    if sha and gdate:
        bits.append("Game updated: %s (commit <code>%s</code>)" % (html.escape(gdate), html.escape(sha)))
    elif sha:
        bits.append("Game commit: <code>%s</code>" % html.escape(sha))
    foot = '<footer class="wiki-foot">%s</footer>' % " &middot; ".join(bits)
    print("Reagents: %d, reactions: %d, filter pages: %d, game commit: %s" % (
        len(REAGENTS), len(REACTIONS), len(filter_ids), sha or "unknown"))
    print("Embeds: microwave recipes %d, technologies %d, lawsets %d" % (
        len(MICROWAVE_RECIPES), len(TECHNOLOGIES), len(LAWSETS)))
    patched = 0
    for eid, e in entries.items():
        t = (e.get("text") or "").lstrip("/")
        xf = RES / t
        if not t or not xf.is_file():
            continue
        raw = xf.read_text(encoding="utf-8", errors="ignore")
        if not any(t in raw for t in ("GuideReagent", "GuideMicrowaveGroupEmbed", "GuideTechDisciplineEmbed", "GuideLawsetListEmbed")):
            continue
        page = OUT / (eid + ".html")
        if not page.is_file():
            continue
        raw = re.sub(r'<GuideReagentGroupEmbed\s+Group="([^"]+)"\s*/?>', r'\n\n@@@RG:\1@@@\n\n', raw)
        raw = re.sub(r'<GuideReagentEmbed\s+Reagent="([^"]+)"\s*/?>', r'\n\n@@@RX:\1@@@\n\n', raw)
        raw = re.sub(r'<GuideMicrowaveGroupEmbed\s+Group="([^"]+)"\s*/?>', r'\n\n@@@MW:\1@@@\n\n', raw)
        raw = re.sub(r'<GuideTechDisciplineEmbed\s+Discipline="([^"]+)"\s*/?>', r'\n\n@@@TD:\1@@@\n\n', raw)
        raw = re.sub(r'<GuideLawsetListEmbed\s*/?>', r'\n\n@@@LL@@@\n\n', raw)
        images = set()
        try:
            body = B.xml_to_html(raw, images, protos, loc)
        except Exception as exc:
            print("Reagent page failed %s: %s" % (eid, exc))
            continue
        body = re.sub(r'(?:<p>)?@@@RG:([^@]+)@@@(?:</p>)?', lambda m: reagent_group_html(m.group(1), loc), body)
        body = re.sub(r'(?:<p>)?@@@RX:([^@]+)@@@(?:</p>)?', lambda m: reagent_card(m.group(1), loc), body)
        body = re.sub(r'(?:<p>)?@@@MW:([^@]+)@@@(?:</p>)?', lambda m: microwave_group_html(m.group(1), protos, loc), body)
        body = re.sub(r'(?:<p>)?@@@TD:([^@]+)@@@(?:</p>)?', lambda m: tech_discipline_html(m.group(1), protos, loc), body)
        body = re.sub(r'(?:<p>)?@@@LL@@@(?:</p>)?', lambda m: lawset_list_html(loc), body)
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
        if f.stem in filter_ids and 'id="pgq"' not in s:
            marker = '<article class="doc">'
            i = s.find(marker)
            if i >= 0:
                s = s[:i] + marker + FILTER_HTML + s[i + len(marker):]
        if '<footer class="wiki-foot"' not in s:
            end = s.find("</article>")
            if end >= 0:
                s = s[:end] + foot + s[end:]
        f.write_text(s, encoding="utf-8")
        n += 1
    print("UI scripts added to %d pages" % n)
    build_search_index()


if __name__ == "__main__":
    main()
