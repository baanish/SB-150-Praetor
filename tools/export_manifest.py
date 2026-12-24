"""Pin the art exports: art/export-manifest.json holds the SHA-256 of every file under art/export*.

  python tools/export_manifest.py           fail if an export differs from its pin
  python tools/export_manifest.py --write   pin what is there, after an intended export
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "art/export-manifest.json"

found = {path.relative_to(ROOT).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
         for folder in sorted((ROOT / "art").glob("export*")) if folder.is_dir()
         for path in sorted(folder.rglob("*")) if path.is_file()}
if "--write" in sys.argv:
    MANIFEST.write_text(json.dumps(found, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"pinned {len(found)} exports")
else:
    pinned = json.loads(MANIFEST.read_text(encoding="utf-8"))
    differ = sorted(name for name in found.keys() | pinned.keys() if found.get(name) != pinned.get(name))
    for name in differ:
        print("export differs:", name)
    if differ:
        sys.exit("EXPORT FAIL: run git lfs pull, or pin an intended export with --write")
    print(f"{len(found)} exports match")
