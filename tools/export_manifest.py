"""Pin the art exports: art/export-manifest.json holds the SHA-256 of every file under art/export*, and of the panel plan
the skin was painted from, so a plan changed without a repaint differs too.

  python tools/export_manifest.py           fail if an export differs from its pin
  python tools/export_manifest.py --write   pin what is there, after an intended export
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "art/export-manifest.json"
PLAN = [ROOT / "art/panel_plan" / name for name in ("paint.py", "plan.py", "writing.json")]

exports = [path for folder in sorted((ROOT / "art").glob("export*")) if folder.is_dir() for path in sorted(folder.rglob("*")) if path.is_file()]
found = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in exports + PLAN}
if "--write" in sys.argv:
    MANIFEST.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"pinned {len(found)} exports")
else:
    pinned = json.loads(MANIFEST.read_text(encoding="utf-8"))
    differ = sorted(name for name in found.keys() | pinned.keys() if found.get(name) != pinned.get(name))
    for name in differ:
        print("export differs:", name)
    if differ:
        sys.exit("EXPORT FAIL: run git lfs pull; after a change of the panel plan run art/panel_plan/paint.py; pin an intended export with --write")
    print(f"{len(found)} exports match")
