# Licence and provenance notice — MVS - Moog's Voyager Structures (Horizon port)

This port is **LGPL-3.0-only**, the same licence as the original. `LICENSE` here
is the full GNU Lesser General Public License v3.0 with the original copyright,
`COPYING` is the GNU GPL v3.0 it incorporates by reference, and this repository
carries the **complete corresponding source** of the port: the carried content
(`content/`), the hand patches (`patches/`) and the tools that generate and build
them (`tools/`). This file records where each piece came from.

## Licence, as read from the mod's own files

| Source | Read |
|---|---|
| `MoogsVoyagerStructures-universal-1.21-5.1.3.jar` (`ports/_shared/carry-work/mvs/`, 2,234,287 B, SHA-256 `07dba4e4d81bd342bf5000be19da1e5132a242d6c591da46e6d2e73aeebe5103`) | `META-INF/neoforge.mods.toml` **and** `META-INF/mods.toml`: `license = 'GNU Lesser General Public License v3.0'`, `authors = 'FinnDog'`, `credits = 'Built by Phantax'` |
| The same jar | **no** `LICENSE`/`COPYING`/`NOTICE` file inside — the loader metadata is the declaration |
| Upstream repository `Moog-s-Mods/MoogsVoyagerStructures` (branch `1.21-datapack`) | LGPL-3.0 |
| `ports/_shared/licence-audit.csv` | `mvs … LGPL-3.0-only / LGPL … rank 1, LGPL` |

**Note for reviewers:** Modrinth's project-level field (and therefore
`atm10-sources.csv`) says MIT; the mod's own files say LGPL-3.0, and the campaign
follows the jar. The port and everything in this repository are under
LGPL-3.0-only.

`LICENSE` is the canonical GNU LGPL v3.0 text (Free Software Foundation), with
the original copyright line (`FinnDog`, built by Phantax) and the port line added
at the end. `COPYING` is the canonical GNU GPL v3.0 text that the LGPL
incorporates by reference.

## Content

| What | Where it comes from |
|---|---|
| `content/assets/`, `content/data/` (823 files: 130 structures, 116 structure sets, 170 template pools, 13 processor lists, 355 NBT templates, 32 loot tables, 4 `mvs:` biome tags, `en_us.json`) | The jar above, carried by `horizon-port-pack carry` and mapped to 26.3: the library's structure types → `minecraft:jigsaw` + Horizon keys, `advanced_random_spread` → `minecraft:random_spread` (spacing/separation × 1.65), versioned pool element → `minecraft:single_pool_element`, `spawner_randomizing_processor` → `horizon:spawner_mobs`. The counts are read back from the jar by `tools/verify_content.py`. |
| `content/data/c/tags/worldgen/biome/*.json` (16 files) | **Not from the jar**: NeoForge 1.21.1's own generated `c:` biome tags, fetched from `neoforged/NeoForge@1.21.1`, with nested `#c:` references resolved and `#forge:` entries dropped. They are load-bearing (26.3 ships none). `patches/SOURCES.md` has the table. |
| 60 NBT templates with `minecraft:chain` → `minecraft:iron_chain` | Hand patch for 26.3's rename; a byte substitution in the compressed NBT, not a re-encode. |
| `content/mvs.hmod` | Built from `content/` at the campaign pin; byte-identical on a rebuild. |

No Java was translated: the jar has zero classes. The worldgen behaviour a
structure gets at 26.3 (`start_checks`, `piece_limited`,
`enhanced_terrain_adaptation`, `spawner_mobs`) is Horizon's own engine code.

## Icon

`icon.png` is the jar's `assets/mvs/icon.png` (256×256), resized to 128×128.

## Distribution

Local-only until the maintainer approved publication; this repository is that
publication, under LGPL-3.0-only with the complete source and these notices.
