# MVS - Moog's Voyager Structures — a Horizon port

**MVS - Moog's Voyager Structures** is a Minecraft mod. A forge & fabric mod designed to add more vanilla style structures into the game. This repository is a **port of it to [Horizon](https://github.com/horizon-rust/horizon)**, the Rust engine for Minecraft Java 26.3. It carries the complete source of the port plus the content files it ships, and installs as a single `.hmod` package.

Upstream: [Moog-s-Mods/MoogsVoyagerStructures](https://github.com/Moog-s-Mods/MoogsVoyagerStructures) — licence **LGPL-3.0-only**.

| | |
|---|---|
| Upstream mod | MVS - Moog's Voyager Structures ([source](https://github.com/Moog-s-Mods/MoogsVoyagerStructures)) |
| Ported to | Horizon 0b14f8a, Minecraft Java 26.3, mod API `0.2` |
| Package | `mvs.hmod` (install it with the Horizon launcher) |
| Licence | **LGPL-3.0-only** — the upstream mod's licence; see [Licence and credit](#licence-and-credit) |

## What this port implements

- 160+ structures carried to 26.3: villages, towers, cathedrals, wells and carts, with their

## Not yet ported

- **Nothing is re-tiered.** The mod is data-only; the structures' own behaviour
- **Library dependency not carried.** `moogs_structures` (a Java library) is
- **`when_replacing`** (one structure set's alternate spread while a preset
- **Versioned templates beyond 26.3 are carried but unused.** The jar's
- **`/place structure` needs a real worldgen surface.** A structure whose
- **Start checks are part of the data and can refuse a `/place`.** Structures
- **The mod's own `mvs.releases`/`mvs.kofi`/`modmenu.*` lang keys** have no
- **Spawner mobs were verified statically, not by mob spawning.** The 8

## Installing

1. Install the [Horizon launcher](https://github.com/horizon-rust/horizon/releases) (0.2.70 or newer).
2. Add `mvs.hmod` to the instance's mods.
3. The package is pinned to a specific Horizon build; the launcher checks that pin.

## Licence and credit

MVS - Moog's Voyager Structures was created by its upstream authors; the code, models and assets in the original mod
remain theirs and are used here under **LGPL-3.0-only**. The Rust in this repository is a clean-room
rewrite for Horizon, not a translation of the original source.

- `LICENSE` — the upstream licence text.
- `LICENSE-NOTICE.md` — what this port carries and where it came from.
- The upstream project: https://github.com/Moog-s-Mods/MoogsVoyagerStructures

## Technical details

```
horizon-mod.toml   package manifest (id, version, api, [native] pin)
Cargo.toml         the crate; depends on `horizon-mod-api` from the fetched SDK
src/               lib.rs (the one `impl Hooks`), runtime.rs (pure logic + tests), glue
assets/ data/      the content the package ships
tools/             content generators and the e2e scenario
```

- Build: `cargo horizon-mod build` (packages; it does not compile against the game).
- Test: `cargo test`, `cargo clippy --all-targets -- -D warnings`.
- In-game: `ports/tools/launcher-game.sh run mvs` in the campaign tree, or install the
  `.hmod` and play; the harness scenario is `tools/e2e.sh`.

This repository is generated from the campaign's port at `ports/mvs/`; the port's own
`notes.md` is the full record (decisions, traps, evidence).
