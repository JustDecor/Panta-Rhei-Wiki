from pathlib import Path

p = Path('scripts/ui_fix.py')
s = p.read_text(encoding='utf-8')

# 1. Hide headings that have no visible matching content under them.
anchor = "    var count=document.getElementById('pgcount');\n    var apply=function(scroll){"
assert s.count(anchor) == 1, 'anchor count'
head_fn = '''    var filterHeads=function(active){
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
'''
s = s.replace(anchor, head_fn + anchor, 1)

a2 = "        art.querySelectorAll('table').forEach(function(t){ t.style.display=''; });\n        if(count) count.textContent='';\n        return;"
assert s.count(a2) == 1, 'a2 count'
s = s.replace(a2, "        art.querySelectorAll('table').forEach(function(t){ t.style.display=''; });\n        filterHeads(false);\n        if(count) count.textContent='';\n        return;", 1)

a3 = "      if(count) count.textContent=shown+(shown===1?' match':' matches');\n      if(scroll && first) reveal(first);"
assert s.count(a3) == 1, 'a3 count'
s = s.replace(a3, "      filterHeads(true);\n" + a3, 1)

# 2. Keep UI text (filter placeholder, TOC, footer) out of the search index.
a4 = "        body = re.sub(r'<(script|style)\\b[^>]*>.*?</\\1>', ' ', body, flags=re.I | re.S)"
assert s.count(a4) == 1, 'a4 count'
new4 = ("        body = re.sub(r'<(script|style|nav|footer)\\b[^>]*>.*?</\\1>', ' ', body, flags=re.I | re.S)\n"
        "        body = re.sub(r'<div class=\"pgfilter\">.*?</div>', ' ', body, flags=re.I | re.S)")
s = s.replace(a4, new4, 1)

p.write_text(s, encoding='utf-8')

for f in (Path('.github/patch_filter_headings.py'), Path('.github/workflows/patch-filter.yml')):
    if f.exists():
        f.unlink()
print('patched')
