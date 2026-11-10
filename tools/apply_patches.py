#!/usr/bin/env python3
"""Re-apply the port's hand decisions after a fresh `horizon-port-pack carry`.

The carry deletes `content/carry` and `content/outside` on every run, so the
patches live in `patches/` and this script copies them over the carried tree.
It is idempotent and prints what it changed.

Two patches, both fidelity fixes the raw carry cannot express:

1. `patches/c-tags/` — the NeoForge convention biome tags the jar's structures
   name (`#c:is_overworld`, `#c:is_jungle`, ...). 26.3 ships no `data/c/tags`,
   and an unknown biome tag resolves to nothing, so without these 119 of the
   130 overworld jigsaws would never place. The values are NeoForge 1.21.1's
   own generated `data/c/tags/worldgen/biome/*.json` with the nested `#c:`
   references resolved and the optional `#forge:` entries dropped (Horizon has
   no `forge:` data).

2. `minecraft:chain` -> `minecraft:iron_chain` in the carried structure NBT.
   26.3 renamed the block; the template block-state parser reads an unknown id as
   air, so 60 templates would silently lose their chains. The palette string
   is length-prefixed in NBT, so the exact encoded bytes are rewritten and the
   stream re-gzipped.
"""

from __future__ import annotations

import gzip
import json
import shutil
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
CONTENT = PORT / "content"
PATCHES = PORT / "patches"

OLD = b"\x00\x0fminecraft:chain"
NEW = b"\x00\x14minecraft:iron_chain"


def copy_tags() -> int:
    src = PATCHES / "c-tags" / "worldgen" / "biome"
    dst = CONTENT / "data" / "c" / "tags" / "worldgen" / "biome"
    dst.mkdir(parents=True, exist_ok=True)
    names = sorted(p.name for p in src.glob("*.json"))
    for name in names:
        shutil.copyfile(src / name, dst / name)
    return len(names)


def rewrite_chain() -> tuple[int, int]:
    files = 0
    total = 0
    root = CONTENT / "data" / "mvs" / "structure"
    for path in sorted(root.rglob("*.nbt")):
        raw = path.read_bytes()
        gz = raw[:2] == b"\x1f\x8b"
        data = gzip.decompress(raw) if gz else raw
        hits = data.count(OLD)
        if not hits:
            continue
        data = data.replace(OLD, NEW)
        out = gzip.compress(data, mtime=0) if gz else data
        path.write_bytes(out)
        files += 1
        total += hits
    return files, total


def check() -> list[str]:
    problems = []
    tags = sorted((CONTENT / "data" / "c" / "tags" / "worldgen" / "biome").glob("*.json"))
    if len(tags) != 16:
        problems.append(f"expected 16 c: biome tags, found {len(tags)}")
    for path in tags:
        doc = json.loads(path.read_text())
        if not doc.get("values"):
            problems.append(f"{path.name}: empty values")
    left = 0
    for path in (CONTENT / "data" / "mvs" / "structure").rglob("*.nbt"):
        raw = path.read_bytes()
        data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        left += data.count(OLD)
    if left:
        problems.append(f"{left} palette entries still name minecraft:chain")
    return problems


def main() -> int:
    mods = (PORT / "content" / "horizon-mod.toml")
    if not mods.is_file():
        print(f"missing {mods}: run the carry into ports/mvs/content first", file=sys.stderr)
        return 1
    tags = copy_tags()
    files, blocks = rewrite_chain()
    print(f"c: biome tags copied: {tags}")
    print(f"structure templates rewritten minecraft:chain -> minecraft:iron_chain: {files} files, {blocks} palette entries")
    problems = check()
    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1
    print("patches applied and verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
