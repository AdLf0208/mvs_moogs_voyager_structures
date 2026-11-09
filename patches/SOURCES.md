# Patches on top of the carry

`tools/apply_patches.py` re-applies two decisions after every
`horizon-port-pack carry` (the carry deletes and rewrites `content/carry`).

## 1. `c-tags/` — the NeoForge convention biome tags the jar's structures name

119 of the 130 structures select biomes through `#c:` tags (`#c:is_overworld` 58,
`#c:is_taiga` 11, `#c:is_jungle` 9, …), plus `#c:is_nether` for the Nether ones.
NeoForge 1.21.1 ships `data/c/tags/worldgen/biome/*.json`; 26.3 ships none, and
Horizon's worldgen loader resolves an unknown biome tag to an empty set, so every
one of those structures would be unable to start (proved in game:
`NO_CTAGS=1 tools/e2e.sh` — `mvs:house` "Could not find", while `mvs:cherry_tree`,
which uses the mod's own `#mvs:` tag, still starts).

The files are NeoForge **1.21.1**'s generated tags, from
`https://raw.githubusercontent.com/neoforged/NeoForge/1.21.1/src/generated/resources/data/c/tags/worldgen/biome/<name>.json`
(fetched 2026-11-07), with two mechanical edits:

- nested `#c:` references resolved to their members
  (`#c:is_flower_forest`, `#c:is_mountain/peak`, `#c:is_mountain/slope`,
  `#c:is_shallow_ocean`, `#c:is_deep_ocean` — read from the same tree);
- the optional `{"id": "#forge:…", "required": false}` entries dropped: Horizon has no
  `forge:` data and they resolve to nothing anyway.

Vanilla tag references (`#minecraft:is_overworld`, `#minecraft:is_jungle`, …) are kept
as references so the tag follows 26.3's actual biome list (which adds `dappled_forest`,
`sulfur_caves`, and so on).

| tag | values |
|---|---|
| `c:is_overworld` | `#minecraft:is_overworld` |
| `c:is_nether` | `#minecraft:is_nether` |
| `c:is_forest` | `#minecraft:is_forest` |
| `c:is_jungle` | `#minecraft:is_jungle` |
| `c:is_savanna` | `#minecraft:is_savanna` |
| `c:is_taiga` | `#minecraft:is_taiga` |
| `c:is_beach` | `#minecraft:is_beach` |
| `c:is_ocean` | `#minecraft:is_ocean` |
| `c:is_snowy` | snowy_beach, snowy_plains, ice_spikes, snowy_taiga, grove, snowy_slopes, jagged_peaks, frozen_peaks |
| `c:is_mushroom` | mushroom_fields |
| `c:is_birch_forest` | birch_forest, old_growth_birch_forest |
| `c:is_desert` | desert |
| `c:is_swamp` | swamp, mangrove_swamp |
| `c:is_plains` | plains, sunflower_plains |
| `c:is_floral` | flower_forest, sunflower_plains, cherry_grove, meadow |
| `c:is_mountain` | `#minecraft:is_mountain`, jagged_peaks, frozen_peaks, stony_peaks, snowy_slopes, meadow, grove, cherry_grove |

## 2. `minecraft:chain` → `minecraft:iron_chain` in the structure NBT

26.3 renamed the block (`minecraft:chain` is absent from the prepared 26.3 block
table; `minecraft:iron_chain` is present). `StructureTemplate`'s block-state reader
turns an unknown id into air, so 60 templates (62 palette entries, the wells, towers,
cathedral corridors and desert pumps among them) would silently lose their chains.
`apply_patches.py` rewrites the length-prefixed palette string in the gzipped NBT and
re-gzips it (`mtime=0`); it is a byte substitution, not a re-encode, and is idempotent.

No other block, item or entity id in the 355 templates, the 32 loot tables or the
worldgen JSON is unknown to 26.3 (`tools/verify_content.py`).
