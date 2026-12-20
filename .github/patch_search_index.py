from pathlib import Path

p = Path("scripts/ui_fix.py")
s = p.read_text(encoding="utf-8")
if "import json" not in s:
    s = s.replace("import html\n", "import html\nimport json\n", 1)

fn = r'''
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
        body = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', ' ', body, flags=re.I | re.S)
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


'''
if "def build_search_index()" not in s:
    anchor = "def main():\n"
    assert anchor in s
    s = s.replace(anchor, fn + anchor, 1)

old_call = '    print("UI scripts added to %d pages" % n)\n'
if "build_search_index()\n" not in s:
    assert old_call in s
    s = s.replace(old_call, old_call + '    build_search_index()\n', 1)

p.write_text(s, encoding="utf-8")
print("patched ui_fix.py")
