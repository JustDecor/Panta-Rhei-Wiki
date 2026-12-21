from pathlib import Path
p = Path("scripts/build.py")
s = p.read_text(encoding="utf-8")
old = '    return \'<h2>%s</h2><p class="lead">Construction graph <code>%s</code>. Rows show how one item turns into another.</p>%s\' % (html.escape(g["id"]), html.escape(g["id"]), table)'
new = '    return \'<h2>%s</h2><p class="lead">Construction graph <code>%s</code>. Rows show how one item turns into another.</p>%s\' % (html.escape(pretty(g["id"])), html.escape(g["id"]), table)'
if old not in s:
    raise SystemExit("pattern not found")
p.write_text(s.replace(old, new), encoding="utf-8")
print("patched build.py")
