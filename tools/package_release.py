"""Package a finished Praetor release build. Publishes nothing.

  python tools/package_release.py                 packages build/release/Praetor.dll
  python tools/package_release.py --dll <file>

Writes build/package/v<version>/:

  Praetor-v<version>-nomm.zip          flat, for NOMM; its name sorts first among the release assets
  Praetor-v<version>-plugin-only.zip   BepInEx/plugins/baanish.praetor/, extracted beside NuclearOption.exe
  SHA256SUMS.txt                       both zips
  Praetor-v<version>-nomnom.json       the mod catalog's listing; not a release asset

Both zips hold Praetor.dll, meta.json, README.md and LICENSE. docs/RELEASE.md lists what is refused.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import UnityPy

ROOT = Path(__file__).resolve().parents[1]
MOD_ID = "baanish.praetor"
CENTURION_ID = "baanish.centurion"
SOURCE = "https://github.com/baanish/SB-150-Praetor/blob"


def fail(why):
    sys.exit(f"PACKAGE FAIL: {why}")


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def attribute(dll, *strings):
    """The version that follows these strings in one of the plugin's BepInEx attributes."""
    lead = b"".join(bytes([len(s)]) + s.encode() for s in strings)
    versions = {m.decode() for m in re.findall(re.escape(lead) + rb"[\x05-\x0f](\d+\.\d+\.\d+)", dll)}
    if len(versions) != 1:
        fail(f"Praetor.dll names {sorted(versions) or 'no version'} for {strings[0]}")
    return versions.pop()


def embedded_bundle(dll):
    """The aircraft's bundle: a resource, stored behind its four byte length."""
    at = dll.find(b"UnityFS\0")
    if at < 0:
        fail("Praetor.dll carries no bundle")
    return dll[at:at + int.from_bytes(dll[at - 4:at], "little")]


def bundle_version(bundle):
    for reader in UnityPy.load(bundle).objects:
        if reader.type.name == "TextAsset" and reader.peek_name() == "patch_manifest":
            return json.loads(reader.read_typetree()["m_Script"].lstrip("\ufeff"))["modVersion"]
    fail("the bundle has no patch_manifest")


def game_version(game):
    """The version on the installed game's main menu."""
    levels = [p for p in (game / "NuclearOption_Data").glob("level*") if re.fullmatch(r"level\d+", p.name)]
    found = {m.decode() for p in levels for m in re.findall(rb"Early Access Version (\d+\.\d+(?:\.\d+)?)", p.read_bytes())}
    if len(found) != 1:
        fail(f"expected one game version in {game}, found {sorted(found)}")
    return found.pop()


def write_zip(path, folder, files, date):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            entry = zipfile.ZipInfo(folder + name, date)
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, files[name])


parser = argparse.ArgumentParser()
parser.add_argument("--dll", type=Path, default=ROOT / "build/release/Praetor.dll")
dll_path = parser.parse_args().dll
if not dll_path.is_file():
    fail(f"no {dll_path}; run tools/Build-Praetor.ps1 first")
dll = dll_path.read_bytes()
paths = json.loads((ROOT / "tools/local-paths.json").read_text(encoding="utf-8"))

if b"AgenticState" in dll:
    fail("Praetor.dll is a -Dev build")
build_paths = re.findall(rb"[A-Za-z]:[\\/][^\0]{1,200}?\.pdb", dll) + re.findall(rb"[A-Za-z]:[\\/]Users[\\/][ -~]{1,80}", dll)
if build_paths:
    fail(f"Praetor.dll carries a path of the PC that built it: {build_paths[0].decode(errors='replace')}")

version = attribute(dll, MOD_ID, "SB-150 Praetor")
project = re.search(rb"(\d+\.\d+\.\d+)\+([0-9a-f]{40})", dll)
if not project:
    fail("Praetor.dll does not name the commit it was built from")
project_version, commit = (group.decode() for group in project.groups())
bundle = embedded_bundle(dll)
mod_version = bundle_version(bundle)
if not version == project_version == mod_version:
    fail(f"versions differ: plugin {version}, project {project_version}, modinfo {mod_version}")

if git("status", "--porcelain").stdout:
    fail("the working tree has uncommitted changes")
if git("diff", "--quiet", commit, "HEAD", "--", "src", "unity", "art").returncode:
    fail(f"src, unity or art changed since {commit[:7]}, which Praetor.dll was built from")

game = game_version(Path(paths["game"]))
for doc in "README.md", "docs/player/KNOWN-ISSUES.md":
    named = set(re.findall(r"Nuclear Option (\d+\.\d+(?:\.\d+)?)", (ROOT / doc).read_text(encoding="utf-8")))
    if named != {game}:
        fail(f"{doc} names game version {sorted(named)}, but {game} is installed")

template = (ROOT / "packaging/NOMNOM-MANIFEST.template.json").read_text(encoding="utf-8")
template = template.replace("@VERSION@", version).replace("@GAME_VERSION@", game)
artifact = json.loads(template)["artifacts"][0]
for dependency in artifact["dependencies"]:
    needed = attribute(dll, dependency["id"])
    if [int(n) for n in dependency["version"].split(".")] < [int(n) for n in needed.split(".")]:
        fail(f"Praetor.dll needs {dependency['id']} {needed}, the listing only {dependency['version']}")
centurion = next(d["version"] for d in artifact["dependencies"] if d["id"] == CENTURION_ID)
centurion_bundle = Path(paths["centurion_release"]) / f"centurion_{centurion}.nobp"
if not centurion_bundle.is_file():
    fail(f"no {centurion_bundle} to compare the assets with")
with tempfile.TemporaryDirectory() as folder:
    extracted = Path(folder) / f"praetor_{version}.nobp"
    extracted.write_bytes(bundle)
    if subprocess.run([sys.executable, str(ROOT / "tools/check_shared_assets.py"), str(extracted), str(centurion_bundle)]).returncode:
        fail(f"the bundle does not fit {centurion_bundle.name}")

readme = (ROOT / "README.md").read_text(encoding="utf-8")
readme = re.sub(r"\]\((?![a-z]+:|#)([^)]+)\)", rf"]({SOURCE}/v{version}/\1)", readme)
meta = {"id": MOD_ID, "artifact": {**artifact, "fileName": "Praetor.dll", "downloadUrl": "", "hash": "sha256:" + sha256(dll)}}
files = {
    "Praetor.dll": dll,
    "meta.json": (json.dumps(meta, indent=2) + "\n").encode(),
    "README.md": readme.encode(),
    "LICENSE": (ROOT / "LICENSE").read_text(encoding="utf-8").encode(),
}
out = ROOT / f"build/package/v{version}"
out.mkdir(parents=True, exist_ok=True)
nomm, plugin_only = out / f"Praetor-v{version}-nomm.zip", out / f"Praetor-v{version}-plugin-only.zip"
# The commit's time: the same DLL gives the same zip, and BepInEx, which rereads a plugin only when its file date changes,
# notices an update.
date = time.gmtime(int(git("show", "-s", "--format=%ct", commit).stdout))[:6]
write_zip(nomm, "", files, date)
write_zip(plugin_only, f"BepInEx/plugins/{MOD_ID}/", files, date)
sums = "".join(f"{sha256(path.read_bytes())}  {path.name}\n" for path in (nomm, plugin_only))
(out / "SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
listing = template.replace("@SHA256@", sha256(nomm.read_bytes()))
(out / f"Praetor-v{version}-nomnom.json").write_text(listing, encoding="utf-8", newline="\n")
print(sums, end="")
print(f"PACKAGE PASS: {out}, version {version}, game {game}, needs Centurion {centurion}, built from {commit[:7]}")
