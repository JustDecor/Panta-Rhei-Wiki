#!/usr/bin/env python3
"""Add a search box to the sidebar of every built wiki page.

Usage: python scripts/add_search.py <site-dir>
"""
import sys
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "site")

BOX = ('<div class="searchbox"><input id="navsearch" type="search" '
       'placeholder="Search pages..." aria-label="Search pages" autocomplete="off"></div>')

CSS = ("<style>"
       ".searchbox{position:sticky;top:0;z-index:3;background:#10141b;padding:0 12px 10px}"
       "#navsearch{width:100%;padding:8px 10px;border:1px solid var(--line);border-radius:8px;"
       "background:var(--panel2);color:var(--txt);font-size:14px;outline:none}"
       "#navsearch:focus{border-color:var(--accent)}"
       ".menu .hide{display:none}"
       "</style>")

JS = """<script>
(function(){
  var inp=document.getElementById('navsearch');
  if(!inp) return;
  var menu=document.querySelector('.menu');
  if(!menu) return;
  function pageText(href){
    if(!href) return '';
    var k=href.split('#')[0].split('?')[0];
    var idx=window.WIKI_INDEX;
    return (idx && idx[k]) ? idx[k] : '';
  }
  function matches(a, toks){
    var txt=(a.textContent+' '+pageText(a.getAttribute('href'))).toLowerCase();
    return toks.every(function(t){ return txt.indexOf(t)>=0; });
  }
  function run(){
    var q=inp.value.trim().toLowerCase();
    var links=Array.prototype.slice.call(menu.querySelectorAll('a'));
    var dets=Array.prototype.slice.call(menu.querySelectorAll('details.fld')).reverse();
    if(!q){
      links.forEach(function(a){a.classList.remove('hide');});
      dets.forEach(function(d){
        d.classList.remove('hide');
        if(d.dataset.so==='1'){d.open=false; delete d.dataset.so;}
      });
      return;
    }
    var toks=q.split(/\s+/).filter(function(t){return t.length>0;});
    links.forEach(function(a){
      a.classList.toggle('hide', !matches(a,toks));
    });
    dets.forEach(function(d){
      var own=d.querySelector(':scope>summary>a');
      var any=!!d.querySelector('a:not(.hide)');
      if(any && own) own.classList.remove('hide');
      d.classList.toggle('hide', !any);
      if(any && !d.open){ d.open=true; d.dataset.so='1'; }
    });
  }
  inp.addEventListener('input', run);
  inp.addEventListener('keydown', function(e){ if(e.key==='Escape'){ inp.value=''; run(); } });
})();
</script>"""


def main():
    n = 0
    for f in sorted(OUT.glob("*.html")):
        s = f.read_text(encoding="utf-8")
        if 'id="nav"' not in s or 'id="navsearch"' in s:
            continue
        s = s.replace("</head>", CSS + "</head>", 1)
        s = s.replace('<div class="menu">', BOX + '<div class="menu">', 1)
        s = s.replace("</body>", '<script src="search-index.js"></script>' + JS + "</body>", 1)
        f.write_text(s, encoding="utf-8")
        n += 1
    print("Search box added to %d pages" % n)


if __name__ == "__main__":
    main()
