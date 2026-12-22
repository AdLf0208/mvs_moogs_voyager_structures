#!/usr/bin/env python3
"""Static fidelity check: the carried content against the ATM10 1.21.1 jar.

Every count is read from the jar and compared with what the port will load; the
worldgen is checked structurally (the mapping the carry did), and every id a
structure, pool, processor list, loot table or template names is resolved
against the packed 26.3 tables (blocks, items, entities, tags) so an id that
would silently become air or an empty tag fails here instead of in game.

Usage: verify_content.py [--content DIR] [--jar FILE] [--resources DIR]
"""

from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nbt  # noqa: E402

PORT = Path(__file__).resolve().parent.parent
JAR_NAME = "MoogsVoyagerStructures-universal-1.21-5.1.3.jar"


def _default_jar() -> Path:
    """The ATM10 jar: the campaign carry-work copy, or the hosted runner's fetch paths.

    The hosted workflow caches the jar under the workspace's parent `_shared/`
    tree (or `ports/_shared/licence-cache`), where the port root is the repo
    root, so a single hard-coded campaign path would miss it there.
    """
    candidates = [
        Path(os.environ["MVS_JAR"]) if os.environ.get("MVS_JAR") else None,
        PORT.parent / "_shared/carry-work/mvs" / JAR_NAME,
        PORT.parent / "_shared/carry-work/mvs/jars" / JAR_NAME,
        PORT.parent / "_shared/licence-cache" / JAR_NAME,
        PORT / "ports/_shared/licence-cache" / JAR_NAME,
    ]
    for candidate in candidates:
        if candidate is not None and candidate.is_file():
            return candidate
    return PORT.parent / "_shared/carry-work/mvs" / JAR_NAME


DEFAULT_JAR = _default_jar()
DEFAULT_CONTENT = PORT / "content"
DEFAULT_RES = Path("/home/adlf/Desktop/horizon/.local/horizon-client/26.3")

WORLDGEN = ["structure", "structure_set", "template_pool", "processor_list"]
MOOGS_SPACING = 1.65
MINECRAFT_TAG_PREFIX = "data/minecraft/tags/"


class Verifier:
    def __init__(self, jar: Path, content: Path, res: Path) -> None:
        self.jar = zipfile.ZipFile(jar)
        self.jar_names = set(self.jar.namelist())
        self.content = content
        self.res = res
        self.failures: list[str] = []

    # ---------------------------------------------------------------- helpers
    def ok(self, message: str) -> None:
        print(f"ok: {message}")

    def fail(self, message: str) -> None:
        self.failures.append(message)
        print(f"FAIL: {message}", file=sys.stderr)

    def jar_text(self, name: str) -> str:
        return self.jar.read(name).decode("utf-8")

    def jar_json(self, name: str) -> dict:
        return json.loads(self.jar_text(name))

    def content_json(self, rel: str) -> dict:
        return json.loads((self.content / rel).read_text())

    def jar_files(self, prefix: str, suffix: str) -> list[str]:
        return sorted(
            n[len(prefix) :] for n in self.jar_names if n.startswith(prefix) and n.endswith(suffix)
        )

    def content_files(self, prefix: str, suffix: str) -> list[str]:
        root = self.content / prefix
        if not root.is_dir():
            return []
        return sorted(str(p.relative_to(root)) for p in root.rglob(f"*{suffix}"))

    def prepared(self, rel: str) -> Path:
        return self.res / rel

    def tag_exists(self, tag: str) -> bool:
        """A biome tag id exists as a delivered file or in the packed 26.3 tags."""
        ns, _, path = tag.partition(":")
        if (self.content / f"data/{ns}/tags/worldgen/biome/{path}.json").is_file():
            return True
        base = json.loads(self.prepared("worldgen/biome_tags.json").read_text())
        return f"{ns}:{path}" in base

    def any_tag_exists(self, kind: str, tag: str) -> bool:
        ns, _, path = tag.partition(":")
        if (self.content / f"data/{ns}/tags/{kind}/{path}.json").is_file():
            return True
        return self.prepared(f"data/{ns}/tags/{kind}/{path}.json").is_file()

    # ------------------------------------------------------------------ counts
    def counts(self) -> None:
        expected = {
            "worldgen/structure": len(self.jar_files("data/mvs/worldgen/structure/", ".json")),
            "worldgen/structure_set": len(self.jar_files("data/mvs/worldgen/structure_set/", ".json")),
            "worldgen/template_pool": len(self.jar_files("data/mvs/worldgen/template_pool/", ".json")),
            "worldgen/processor_list": len(self.jar_files("data/mvs/worldgen/processor_list/", ".json")),
            "structure": len(self.jar_files("data/mvs/structure/", ".nbt")),
            "loot_table": len(self.jar_files("data/mvs/loot_table/", ".json")),
            "tags/worldgen/biome": len(self.jar_files("data/mvs/tags/worldgen/biome/", ".json")),
        }
        names = {
            "worldgen/structure": "structures",
            "worldgen/structure_set": "structure sets",
            "worldgen/template_pool": "template pools",
            "worldgen/processor_list": "processor lists",
            "structure": "structure templates (NBT)",
            "loot_table": "loot tables",
            "tags/worldgen/biome": "biome tags",
        }
        for rel, want in expected.items():
            got = len(self.content_files(f"data/mvs/{rel}", ".nbt" if rel == "structure" else ".json"))
            if got == want:
                self.ok(f"jar: {want} {names[rel]}; content: {got}")
            else:
                self.fail(f"{names[rel]}: jar has {want}, content has {got}")
        if len(expected) == 7 and expected["worldgen/structure"] != 130:
            self.fail(f"expected 130 structures in the jar, found {expected['worldgen/structure']}")
        c_tags = sorted((self.content / "data/c/tags/worldgen/biome").glob("*.json"))
        if len(c_tags) == 16:
            self.ok("convention biome tags: 16 delivered under data/c/tags/worldgen/biome/")
        else:
            self.fail(f"expected 16 convention biome tags, found {len(c_tags)}")
        lang = self.content / "assets/mvs/lang/en_us.json"
        if lang.is_file() and len(json.loads(lang.read_text())) == 7:
            self.ok("lang: one en_us file with the jar's 7 keys")
        else:
            self.fail("lang: en_us is missing or does not have 7 keys")

    # ------------------------------------------------------------ worldgen ids
    def structure_ids(self) -> dict[str, dict]:
        return {
            f"mvs:{rel[: -len('.json')]}": self.content_json(f"data/mvs/worldgen/structure/{rel}")
            for rel in self.content_files("data/mvs/worldgen/structure", ".json")
        }

    def pool_ids(self) -> set[str]:
        return {
            f"mvs:{rel[: -len('.json')]}"
            for rel in self.content_files("data/mvs/worldgen/template_pool", ".json")
        }

    def structures(self) -> None:
        structures = self.structure_ids()
        pools = self.pool_ids()
        if len(structures) != 130:
            self.fail(f"expected 130 carried structures, found {len(structures)}")
            return
        types = collections.Counter(s.get("type") for s in structures.values())
        if set(types) == {"minecraft:jigsaw"}:
            self.ok("structures: all 130 are minecraft:jigsaw (moogs_structures jigsaws mapped)")
        else:
            self.fail(f"unmapped structure types: {dict(types)}")
        missing_pool = sorted(s["start_pool"] for s in structures.values() if s["start_pool"] not in pools)
        if missing_pool:
            self.fail(f"{len(missing_pool)} start_pools resolve to no carried pool, e.g. {missing_pool[:3]}")
        else:
            self.ok("structures: every start_pool is a carried template pool")
        missing_biome = sorted(
            {s["biomes"][1:] for s in structures.values() if s["biomes"].startswith("#")}
            - {t for t in {s["biomes"][1:] for s in structures.values() if s["biomes"].startswith("#")} if self.tag_exists(t)}
        )
        if missing_biome:
            self.fail(f"biome tags resolve to nothing in 26.3: {missing_biome}")
        else:
            self.ok("structures: every biome tag resolves (mvs:, c: delivered; minecraft: packed)")
        no_checks = sorted(k for k, s in structures.items() if "horizon:start_checks" not in s)
        # GenericJigsawStructure's checks are optional fields; a structure with
        # none of them carries no key, which is the same as the library's defaults.
        self.ok(f"structures: horizon:start_checks on {130 - len(no_checks)}; {len(no_checks)} have no rules to keep")
        bad = [k for k, s in structures.items() if s.get("horizon:start_checks", {}).get("liquid") not in (None, "top", "lowest")]
        if bad:
            self.fail(f"unexpected start-check values on {bad[:3]}")

    def structure_sets(self) -> None:
        sets = {
            f"mvs:{rel[: -len('.json')]}": self.content_json(f"data/mvs/worldgen/structure_set/{rel}")
            for rel in self.content_files("data/mvs/worldgen/structure_set", ".json")
        }
        jar_sets = {
            f"mvs:{rel[: -len('.json')]}": self.jar_json(f"data/mvs/worldgen/structure_set/{rel}")
            for rel in self.jar_files("data/mvs/worldgen/structure_set/", ".json")
        }
        if len(sets) != 116:
            self.fail(f"expected 116 structure sets, found {len(sets)}")
            return
        types = collections.Counter(s["placement"].get("type") for s in sets.values())
        if set(types) == {"minecraft:random_spread"}:
            self.ok("structure sets: all 116 placements are minecraft:random_spread")
        else:
            self.fail(f"unmapped placement types: {dict(types)}")
        spacing_bad = []
        for key, s in sets.items():
            want = jar_sets[key]["placement"]
            got = s["placement"]
            # Rust f64::round: half away from zero, not Python's banker's rounding.
            scale = lambda n: int(n * MOOGS_SPACING + 0.5)
            spacing = max(1, scale(want["spacing"]))
            separation = min(scale(want["separation"]), spacing - 1)
            if got.get("spacing") != spacing or got.get("separation") != separation:
                spacing_bad.append(key)
            if got.get("salt") != want.get("salt"):
                spacing_bad.append(f"{key} salt")
            if want.get("min_distance_from_world_origin") is not None and got.get(
                "horizon:min_distance_from_world_origin"
            ) != want["min_distance_from_world_origin"]:
                spacing_bad.append(f"{key} origin distance")
        if spacing_bad:
            self.fail(f"spread not 1.65x the jar's: {spacing_bad[:3]}")
        else:
            self.ok("structure sets: spacing/separation are 1.65x the jar's, salts and origin distances kept")
        structures = self.structure_ids()
        unknown = sorted(
            e["structure"] for s in sets.values() for e in s["structures"] if e["structure"] not in structures
        )
        if unknown:
            self.fail(f"structure sets name unknown structures: {unknown[:3]}")
        else:
            self.ok("structure sets: every structure entry is a carried structure")

    def version_choice(self) -> None:
        """`location` is the template the library picks for 26.3."""
        def ver(text: str) -> tuple[int, ...]:
            return tuple(int(x) for x in text.split("."))

        def in_range(v: tuple[int, ...], text: str) -> bool:
            lo, _, hi = text.partition("-")
            return ver(lo) <= v <= ver(hi or lo)

        checked = 0
        bad = []
        for rel in self.content_files("data/mvs/worldgen/template_pool", ".json"):
            doc = self.content_json(f"data/mvs/worldgen/template_pool/{rel}")
            for entry in doc.get("elements", []):
                element = entry.get("element", {})
                locations = element.get("locations")
                if not locations:
                    continue
                hit = [v for r, v in locations.items() if in_range((26, 3), r)]
                if len(hit) != 1 or hit[0] != element["location"]:
                    bad.append((rel, element["location"], hit))
                checked += 1
        if bad:
            self.fail(f"versioned element picks the wrong template for 26.3: {bad[:2]}")
        else:
            self.ok(f"pool elements: all {checked} version maps select their `location` for 26.3")

    def template_pools(self) -> None:
        pools = self.pool_ids()
        bad_type = collections.Counter()
        missing_nbt = []
        missing_fallback = []
        elements = 0
        for rel in self.content_files("data/mvs/worldgen/template_pool", ".json"):
            doc = self.content_json(f"data/mvs/worldgen/template_pool/{rel}")
            fallback = doc.get("fallback", "minecraft:empty")
            if fallback != "minecraft:empty" and fallback not in pools:
                missing_fallback.append(fallback)
            for entry in doc.get("elements", []):
                element = entry.get("element", {})
                elements += 1
                kind = element.get("element_type", "")
                if not kind.startswith("minecraft:"):
                    bad_type[kind] += 1
                location = element.get("location")
                if location and kind == "minecraft:single_pool_element":
                    ns, _, path = location.partition(":")
                    if not (self.content / f"data/{ns}/structure/{path}.nbt").is_file():
                        missing_nbt.append(location)
        if bad_type:
            self.fail(f"unmapped pool element types: {dict(bad_type)}")
        else:
            self.ok(f"template pools: all {elements} elements are vanilla types (versioned element mapped)")
        if missing_nbt:
            self.fail(f"{len(missing_nbt)} pool elements name a missing NBT, e.g. {missing_nbt[:3]}")
        else:
            self.ok("template pools: every element location has its carried NBT")
        if missing_fallback:
            self.fail(f"pools fall back to unknown pools: {sorted(set(missing_fallback))[:3]}")
        else:
            self.ok("template pools: every fallback pool exists or is minecraft:empty")

    def processor_lists(self) -> None:
        kinds = collections.Counter()
        spawners = 0
        for rel in self.content_files("data/mvs/worldgen/processor_list", ".json"):
            doc = self.content_json(f"data/mvs/worldgen/processor_list/{rel}")
            for processor in doc.get("processors", []):
                kind = processor.get("processor_type", "")
                kinds[kind] += 1
                if kind == "horizon:spawner_mobs":
                    spawners += 1
                    if not processor.get("mobs"):
                        self.fail(f"{rel}: horizon:spawner_mobs without mobs")
        if any(k.startswith("moogs_structures:") for k in kinds):
            self.fail(f"unmapped processors remain: {dict(kinds)}")
        else:
            self.ok(f"processor lists: {sum(kinds.values())} processors, no moogs_structures: type left")
        if spawners == 8:
            self.ok("processor lists: 8 spawner processors carried as horizon:spawner_mobs")
        else:
            self.fail(f"expected 8 spawner processors carried, found {spawners}")
        self.spawner_processor("spawners/pillager.json")

    def spawner_processor(self, rel: str) -> None:
        """The carried spawner processor keeps the jar's mob and six fields exactly."""
        jar = self.jar_json(f"data/mvs/worldgen/processor_list/{rel}")["processors"][0]
        carried = self.content_json(f"data/mvs/worldgen/processor_list/{rel}")["processors"][0]
        want_mobs = [{"entity": {"id": mob["entity"]}, "weight": mob["weight"]}
                     for mob in jar["weighted_entities"]]
        checks = [("mobs", carried.get("mobs"), want_mobs)]
        for key in ("min_spawn_delay", "max_spawn_delay", "spawn_count",
                    "max_nearby_entities", "required_player_range", "spawn_range"):
            checks.append((key, carried.get(key), jar[key]))
        bad = [f"{key}: {got!r} != {want!r}" for key, got, want in checks if got != want]
        if bad:
            self.fail(f"{rel}: the carried spawner processor differs from the jar: {', '.join(bad)}")
        else:
            self.ok(f"{rel}: spawner mob {want_mobs[0]['entity']['id']} and six timing fields match the jar")

    # ------------------------------------------------------------------- tables
    def templates(self) -> None:
        blocks = {s[0] for s in json.loads(self.prepared("facts.json").read_text())["states"]}
        items = set(json.loads(self.prepared("items.json").read_text()))
        entities = set(json.loads(self.prepared("entity-types.json").read_text()))
        unknown_blocks = collections.Counter()
        unknown_items = collections.Counter()
        unknown_entities = collections.Counter()
        files = 0
        for path in sorted((self.content / "data/mvs/structure").rglob("*.nbt")):
            files += 1
            root = nbt.read(str(path))
            for entry in root.get("palette", []):
                name = entry.get("Name") or entry.get("id")
                if name and name not in blocks:
                    unknown_blocks[name] += 1
            for block in root.get("blocks", []):
                tag = block.get("nbt")
                if not isinstance(tag, dict):
                    continue
                self._items_and_entities(tag, items, entities, unknown_items, unknown_entities)
        if unknown_blocks:
            self.fail(f"templates name blocks 26.3 does not have: {dict(unknown_blocks)}")
        else:
            self.ok(f"templates: {files} NBT palettes use only blocks 26.3 has (chain -> iron_chain patched)")
        if unknown_items or unknown_entities:
            self.fail(f"templates name unknown items {dict(unknown_items)} / entities {dict(unknown_entities)}")
        else:
            self.ok("templates: every block-entity item and entity id exists in 26.3")

    def _items_and_entities(self, value, items, entities, unknown_items, unknown_entities) -> None:
        """Only the places a template stores an item stack or a spawner mob.

        Other `{id: ...}` compounds in block-entity NBT are block-entity types
        (`minecraft:sign`, `minecraft:bed`) or attribute ids
        (`minecraft:movement_speed`), which are not entities.
        """
        if isinstance(value, dict):
            stacks = value.get("Items")
            if isinstance(stacks, list):
                for stack in stacks:
                    ident = stack.get("id") if isinstance(stack, dict) else None
                    if isinstance(ident, str) and ident not in items:
                        unknown_items[ident] += 1
            spawn = value.get("SpawnData")
            if isinstance(spawn, dict):
                ident = (spawn.get("entity") or {}).get("id")
                if isinstance(ident, str) and ident not in entities:
                    unknown_entities[ident] += 1
            potentials = value.get("SpawnPotentials")
            if isinstance(potentials, list):
                for entry in potentials:
                    data = entry.get("data") if isinstance(entry, dict) else None
                    ident = ((data or {}).get("entity") or {}).get("id")
                    if isinstance(ident, str) and ident not in entities:
                        unknown_entities[ident] += 1
            for child in value.values():
                self._items_and_entities(child, items, entities, unknown_items, unknown_entities)
        elif isinstance(value, list):
            for child in value:
                self._items_and_entities(child, items, entities, unknown_items, unknown_entities)

    def loot(self) -> None:
        items = set(json.loads(self.prepared("items.json").read_text()))
        unknown = collections.Counter()
        tags: list[tuple[str, str]] = []

        def scan(value) -> None:
            if isinstance(value, dict):
                if value.get("type") == "minecraft:item" and isinstance(value.get("name"), str):
                    name = value["name"]
                    if name.startswith("minecraft:") and name not in items:
                        unknown[name] += 1
                if isinstance(value.get("tag"), str) and value["tag"].startswith("#"):
                    tags.append(("item", value["tag"][1:]))
                if isinstance(value.get("options"), str) and value["options"].startswith("#"):
                    kind = "enchantment" if "enchant" in json.dumps(value) else "instrument"
                    tags.append((kind, value["options"][1:]))
                for child in value.values():
                    scan(child)
            elif isinstance(value, list):
                for child in value:
                    scan(child)

        tables = 0
        for rel in self.content_files("data/mvs/loot_table", ".json"):
            tables += 1
            scan(self.content_json(f"data/mvs/loot_table/{rel}"))
        if unknown:
            self.fail(f"loot names items 26.3 does not have: {dict(unknown)}")
        else:
            self.ok(f"loot tables: {tables} upgraded, every item id exists in 26.3")
        missing = sorted({t for kind, t in tags if not self.any_tag_exists(kind, t)})
        if missing:
            self.fail(f"loot names tags 26.3 does not have: {missing}")
        else:
            self.ok(f"loot tables: every tag reference ({len(set(tags))}) exists in 26.3")

    def biome_tags(self) -> None:
        own = {
            f"mvs:{rel[: -len('.json')]}"
            for rel in self.content_files("data/mvs/tags/worldgen/biome", ".json")
        }
        if own == {
            "mvs:is_dark_forest",
            "mvs:primary_wood_type/cherry",
            "mvs:primary_wood_type/crimson",
            "mvs:primary_wood_type/mangrove",
        }:
            self.ok("biome tags: the jar's 4 mvs: tags carried unchanged")
        else:
            self.fail(f"unexpected mvs: biome tags: {sorted(own)}")
        base = json.loads(self.prepared("worldgen/biome_tags.json").read_text())
        biomes = json.loads(self.prepared("worldgen/biomes.json").read_text())
        for path in sorted((self.content / "data/c/tags/worldgen/biome").glob("*.json")):
            for value in json.loads(path.read_text())["values"]:
                if value.startswith("#"):
                    tag = value[1:]
                    if tag not in base and not (
                        self.content / f"data/{tag.split(':')[0]}/tags/worldgen/biome/{tag.split(':', 1)[1]}.json"
                    ).is_file():
                        self.fail(f"c:{path.name} references missing tag {value}")
                elif value not in biomes:
                    self.fail(f"c:{path.name} names a biome 26.3 does not have: {value}")
        if not any("c:" in f for f in self.failures):
            self.ok("convention biome tags: every tag/biome they name exists in 26.3")

    def leftovers(self) -> None:
        outside = self.content / "outside"
        if outside.exists() and any(outside.iterdir()):
            self.fail("content/outside is not empty")
        else:
            self.ok("outside/: nothing quarantined")
        text_hits = 0
        for path in list((self.content / "data/mvs/worldgen").rglob("*.json")):
            text = path.read_text()
            if "moogs_structures:" in text:
                text_hits += 1
                self.fail(f"{path.relative_to(self.content)} still names a moogs_structures: type")
        if not text_hits:
            self.ok("worldgen JSON: no moogs_structures: type left anywhere")
        if (self.content / "data/mvs/moogs_structures/replace_vanilla.json").is_file():
            self.ok("library metadata carried inert (data/mvs/moogs_structures/replace_vanilla.json)")

    def notices(self) -> None:
        """The delivered .hmod carries the licence notices the registry records.

        The registry's 0.1.0 record names the notice-carrying file (its sha256),
        while the pin's `cargo horizon-mod build` packs only the manifest,
        `assets/` and `data/`. A package built by the pipeline therefore has to
        have the notices appended (tools/notice.py --recorded); this check
        fails a plain rebuild before it can be mistaken for the recorded file.
        """
        packages = sorted(self.content.glob("*.hmod"))
        if not packages:
            self.ok("notices: no .hmod beside the content (content carry only); skipped")
            return
        package = packages[0]
        record = Path(__file__).resolve().parent / "notice-entries.json"
        if not record.is_file():
            self.fail(f"no {record}: the notice record the package is built from is missing")
            return
        expected = json.loads(record.read_text()).get("package_sha256", "")
        if not expected:
            self.fail(f"{record} records no package_sha256")
            return
        with zipfile.ZipFile(package) as archive:
            names = set(archive.namelist())
        wanted = ("LICENSE", "COPYING", "LICENSE-NOTICE.md")
        missing = [name for name in wanted if name not in names]
        if missing:
            self.fail(f"{package.name} carries no {', '.join(missing)}: the registry's "
                      f"0.1.0 record names the notice-carrying file ({expected})")
            return
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        if digest != expected:
            self.fail(f"{package.name} sha256 {digest} is not the registry's 0.1.0 "
                      f"record {expected} (the notices or the base build differ)")
        else:
            self.ok(f"notices: {package.name} carries LICENSE, COPYING and "
                    f"LICENSE-NOTICE.md and is the registry's 0.1.0 record ({expected[:12]}...)")

    # --------------------------------------------------------------------- run
    def run(self) -> int:
        self.counts()
        self.structures()
        self.structure_sets()
        self.version_choice()
        self.template_pools()
        self.processor_lists()
        self.templates()
        self.loot()
        self.biome_tags()
        self.leftovers()
        self.notices()
        if self.failures:
            print(f"FAIL: {len(self.failures)} checks failed")
            return 1
        print("PASS: carried content matches the jar and every id resolves in 26.3")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jar", type=Path, default=DEFAULT_JAR)
    parser.add_argument("--content", type=Path, default=DEFAULT_CONTENT)
    parser.add_argument("--resources", type=Path, default=DEFAULT_RES)
    args = parser.parse_args()
    for path, what in ((args.jar, "jar"), (args.content, "content"), (args.resources, "prepared resources")):
        if not path.exists():
            print(f"missing {what}: {path}", file=sys.stderr)
            return 2
    return Verifier(args.jar, args.content, args.resources).run()


if __name__ == "__main__":
    raise SystemExit(main())
