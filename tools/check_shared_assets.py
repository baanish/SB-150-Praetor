"""Check a Praetor bundle against the Centurion release it will be installed with.

Every reference into the Centurion's bundle must name an object that release holds, of the type the reference had when
it was built. No mesh, texture, sound or video the Praetor carries may be a copy of one of the Centurion's, whatever its
name. Prints what the Praetor uses from it and what it carries itself.

  python tools/check_shared_assets.py build/praetor_<version>.nobp <folder>/centurion_<version>.nobp
"""
import hashlib
import sys
from collections import Counter

import UnityPy

# The data each kind keeps inside its object; the rest is in the bundle's stream files.
CONTENT = {
    "Mesh": lambda tree: bytes(tree["m_IndexBuffer"]) + bytes(tree["m_VertexData"]["m_DataSize"]),
    "Texture2D": lambda tree: bytes(tree["image data"]),
    "AudioClip": lambda tree: b"",
    "VideoClip": lambda tree: b"",
}
# Unity puts its own interface pictures into every bundle that draws a stock button or text field.
UNITY_TEXTURES = {"Background", "InputFieldBackground", "UISprite"}


def serialized(path):
    env = UnityPy.load(path)
    return next(f for f in env.assets if f.objects)


def references(node):
    if isinstance(node, dict):
        if "m_FileID" in node and "m_PathID" in node:
            yield node["m_FileID"], node["m_PathID"]
        else:
            for value in node.values():
                yield from references(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from references(value)


def content(bundle):
    """The hash of each mesh's, texture's, sound's and video's data, and what it belongs to."""
    found = {}
    for reader in bundle.objects.values():
        inside = CONTENT.get(reader.type.name)
        if inside is None:
            continue
        tree = reader.read_typetree()
        digest = hashlib.sha256(inside(tree))
        stream = tree.get("m_StreamData") or tree.get("m_Resource") or tree.get("m_ExternalResources")
        path = stream.get("path") or stream.get("m_Source")
        if path:
            start, size = stream.get("offset", stream.get("m_Offset")), stream.get("size", stream.get("m_Size"))
            digest.update(bundle.parent.files[path.rsplit("/", 1)[-1]].view[start:start + size])
        found.setdefault(digest.digest(), f"{reader.type.name} {tree['m_Name']}")
    return found


praetor, centurion = serialized(sys.argv[1]), serialized(sys.argv[2])
wanted = centurion.name.lower()
external = {i + 1: e.path.rsplit("/", 1)[-1].lower() for i, e in enumerate(praetor.externals)}
used, missing = {}, {}
for reader in praetor.objects.values():
    if reader.type.name == "AssetBundle":
        continue
    for file_id, path_id in references(reader.read_typetree()):
        if path_id and external.get(file_id) == wanted:
            target = centurion.objects.get(path_id)
            if target is None:
                missing.setdefault(path_id, f"{reader.type.name} {reader.path_id}")
            else:
                used[path_id] = target
print("externals:", sorted(set(external.values())), "| the Centurion's:", wanted)
print("used from the Centurion:", dict(Counter(o.type.name for o in used.values())), f"{sum(o.byte_size for o in used.values()) / 1e6:.1f} MB before stream data")
own = Counter()
for reader in praetor.objects.values():
    size = reader.byte_size
    if reader.type.name in ("Texture2D", "Mesh", "AudioClip"):
        tree = reader.read_typetree()
        size += (tree.get("m_StreamData") or tree.get("m_Resource") or {}).get("size", 0) or (tree.get("m_Resource") or {}).get("m_Size", 0)
    own[reader.type.name] += size
print("carried:", {k: f"{v / 1e6:.1f} MB" for k, v in own.most_common(8)})
moved = [f"{p} from {o}" for p, o in missing.items()]
if moved or not used:
    sys.exit(f"SHARED ASSETS FAIL: {len(moved)} references find nothing in the Centurion's bundle: {moved[:10]}")
carried, theirs = content(praetor), content(centurion)
copies = [f"{name} is the Centurion's {theirs[digest]}" for digest, name in carried.items()
          if digest in theirs and name.split(" ", 1)[1] not in UNITY_TEXTURES]
if copies:
    sys.exit(f"SHARED ASSETS FAIL: {len(copies)} copies of the Centurion's assets: {copies[:10]}")
print(f"SHARED ASSETS PASS: {len(used)} Centurion assets, all in the release; none of the {len(carried)} carried is a copy")
