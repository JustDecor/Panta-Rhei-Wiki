from pathlib import Path
p = Path("scripts/build.py")
s = p.read_text(encoding="utf-8")
old = 'folder = rel.parts[0] if len(rel.parts) > 1 else "other"'
new = 'folder = rel.parts[0] if len(rel.parts) > 1 else "Other"'
if old not in s:
    raise SystemExit("pattern not found")
p.write_text(s.replace(old, new), encoding="utf-8")
print("patched build.py")
