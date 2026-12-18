#!/usr/bin/env bash
# In-game check for the MVS - Moog's Voyager Structures content port
# (content/data tier: 130 structures, 116 structure sets, 170 template pools,
# 13 processor lists, 355 structure templates, 32 loot tables, 16 restored
# `c:` biome tags), Minecraft 26.3 on the campaign pin 7ec3f5b.
#
# A data-tier port's behaviour is worldgen, so the harness checks the three
# layers a `.hmod` can break without a code error:
#
#   1. static fidelity: tools/verify_content.py compares the carried folder
#      mod with the ATM10 jar (counts, the library -> vanilla worldgen
#      mapping, every id resolved against the packed 26.3 tables).
#   2. worldgen, in a real world: `/locate structure` runs the carried
#      structure sets, their 1.65x spread, the structure's start checks and
#      its biome set. mvs:house and mvs:oak_well need `#c:is_overworld`,
#      mvs:cherry_tree the mod's own `#mvs:primary_wood_type/cherry`, and
#      mvs:nether_well `#c:is_nether` in the Nether; an unknown id must fail.
#   3. placement: `/place structure mvs:oak_well` at a fixed chunk corner
#      (100 blocks from the located site, so nothing natural is in the box)
#      must put the template's own blocks there, `mvs:acacia_well` the
#      acacia template's, and vanilla `minecraft:igloo` the igloo's.
#
# Modes:
#   default      the whole scenario; PASS + EXIT:0.
#   NEGATIVE=1   the same scenario, then a deliberately false assertion on the
#                placed blocks: the run MUST fail (exit 1).
#   SELFTEST=1   the hosted workflow's alias for NEGATIVE=1 (same inverted leg).
#   NO_CTAGS=1   counterfactual: launches a copy of the content without
#                data/c/tags. `/locate structure mvs:house` (a `#c:` biome
#                tag) must fail while `mvs:cherry_tree` (an `#mvs:` tag) still
#                works; PASS + EXIT:0. Proves the restored convention tags are
#                what make the overworld structures start.
#   SKIP_VERIFY=1 skips the jar comparison (debugging only).
set -euo pipefail

CLONE=${CLONE:-$PWD}
PORT=${PORT:-$CLONE}
SHARED=${SHARED:-$CLONE/ports/_shared/bin/horizon-7ec3f5b}
CTL=${CTL:-$SHARED/horizon-ctl}
GAME=${GAME:-$SHARED/horizon-client}
RES=${RES:-${HORIZON_RES:-/home/adlf/Desktop/horizon/.local/horizon-client/26.3}}
SOCK=${SOCK:-/tmp/opencode/mvs-e2e.sock}
NEGATIVE=${NEGATIVE:-0}
SELFTEST=${SELFTEST:-0}
# SELFTEST=1 is the hosted pipeline's name for the inverted leg (the workflow
# sets RUN_SELFTEST when the entry script honours it): same deliberately false
# assertion as NEGATIVE=1, and the run MUST fail.
if [ "$SELFTEST" = 1 ]; then NEGATIVE=1; fi
NO_CTAGS=${NO_CTAGS:-0}
SKIP_VERIFY=${SKIP_VERIFY:-0}
SEED=20261105

[ -x "$CTL" ] || { echo "missing horizon-ctl: $CTL" >&2; exit 1; }
[ -x "$GAME" ] || { echo "missing horizon-client: $GAME" >&2; exit 1; }
[ -d "$RES/assets" ] || { echo "missing prepared resources: $RES" >&2; exit 1; }
[ -f "$PORT/content/horizon-mod.toml" ] || { echo "missing content mod: $PORT/content" >&2; exit 1; }

say() { echo "== $* =="; }
fail() { echo "FAIL: $*" >&2; exit 1; }
ctl() { "$CTL" --socket "$SOCK" "$@"; }
chat() { jq -r '.chat[0] // ""'; }

if [ "$SKIP_VERIFY" = 1 ]; then
    echo "== jar comparison skipped (SKIP_VERIFY=1) =="
else
    say "data fidelity: carried content vs the ATM10 1.21.1 jar"
    python3 "$PORT/tools/verify_content.py" --content "$PORT/content" --resources "$RES" \
        || fail "verify_content.py failed"
fi

SCRATCH=$(mktemp -d /tmp/opencode/mvs-e2e-home.XXXXXX)
export HORIZON_HOME=$SCRATCH/game
export HORIZON_LAUNCHER_HOME=$SCRATCH/launcher
export XDG_DATA_HOME=$SCRATCH/data
export XDG_CONFIG_HOME=$SCRATCH/config
export HORIZON_NO_AUDIO=1
mkdir -p "$(dirname "$SOCK")"
rm -f "$SOCK"
cd "$SCRATCH"

DEV_MOD=$PORT/content
if [ "$NO_CTAGS" = 1 ]; then
    DEV_MOD=$SCRATCH/content-no-ctags
    cp -a "$PORT/content" "$DEV_MOD"
    rm -rf "$DEV_MOD/data/c"
    [ ! -d "$DEV_MOD/data/c/tags" ] || fail "could not remove the c: tags for the counterfactual"
    echo "counterfactual content: $DEV_MOD (data/c/tags removed)"
fi

cleanup() {
    rc=$?
    ctl quit >/dev/null 2>&1 || true
    sleep 1
    rm -rf "$SCRATCH" || true
    echo "EXIT:$rc"
}
trap cleanup EXIT

say "launch (offscreen, creative, Overworld, --dev-mod $(basename "$DEV_MOD"))"
"$CTL" --socket "$SOCK" launch \
    --game "$GAME" --world MvsE2E --seed "$SEED" --creative --offscreen --wait \
    --game-dir "$SCRATCH/game" --resources "$RES" --dev-mod "$DEV_MOD" \
    > "$SCRATCH/launch.json"
jq -c '{dimension, creative, game: .launch.game, socket: .launch.socket, ok: .launch.ok}' \
    "$SCRATCH/launch.json"
ctl wait-ready 240
if ctl logs --lines 4000 2>/dev/null | grep -q "content mods not loaded"; then
    ctl logs --lines 4000 | grep "content mods not loaded" >&2
    fail "the content mod did not load"
fi
ctl logs --lines 4000 | grep -q "content from 1 mod(s)" \
    || fail "the log does not report one loaded content mod"
echo "content mod loaded (no 'content mods not loaded')"

locate_at() { # <dimension command prefix> <structure id>
    ctl command "${1}locate structure $2" | chat
}

# ---------------------------------------------------------------- worldgen
say "worldgen: the carried structure sets locate their structures"
HOUSE=$(locate_at "" mvs:house)
echo "locate mvs:house          -> $HOUSE"
CHERRY=$(locate_at "" mvs:cherry_tree)
echo "locate mvs:cherry_tree    -> $CHERRY"
NETHER=$(locate_at "execute in minecraft:the_nether run " mvs:nether_well)
echo "locate mvs:nether_well    -> $NETHER (the Nether)"
UNKNOWN=$(locate_at "" mvs:not_a_structure)
echo "locate mvs:not_a_structure-> $UNKNOWN"

if [ "$NO_CTAGS" = 1 ]; then
    # The counterfactual: only the restored `c:` tags are gone.
    case "$HOUSE" in
        "Could not find"*) echo "without data/c/tags mvs:house cannot start (its biomes are #c:is_overworld)" ;;
        *) fail "counterfactual: mvs:house was still found without the c: tags: $HOUSE" ;;
    esac
    case "$CHERRY" in
        "The nearest mvs:cherry_tree"*) echo "the mod's own #mvs: tag still starts mvs:cherry_tree" ;;
        *) fail "counterfactual: mvs:cherry_tree should still start: $CHERRY" ;;
    esac
    echo "PASS: the c: biome tags are what make the overworld structures start"
    exit 0
fi

case "$HOUSE" in
    "The nearest mvs:house is at ["*) ;;
    *) fail "mvs:house does not start from its structure set: $HOUSE" ;;
esac
case "$CHERRY" in
    "The nearest mvs:cherry_tree is at ["*) ;;
    *) fail "mvs:cherry_tree (#mvs:primary_wood_type/cherry) does not start: $CHERRY" ;;
esac
case "$NETHER" in
    "The nearest mvs:nether_well is at ["*) ;;
    *) fail "mvs:nether_well (#c:is_nether) does not start in the Nether: $NETHER" ;;
esac
case "$UNKNOWN" in
    "Could not find"*|"There is no structure with type"*) ;;
    *) fail "an unknown structure id was located: $UNKNOWN" ;;
esac

# ------------------------------------------------- the site for /place
WELL=$(locate_at "" mvs:oak_well)
echo "locate mvs:oak_well       -> $WELL"
case "$WELL" in
    "The nearest mvs:oak_well is at ["*) ;;
    *) fail "mvs:oak_well does not start from its structure set: $WELL" ;;
esac
read -r SITE_X SITE_Z <<<"$(echo "$WELL" | python3 -c '
import json, re, sys
text = sys.stdin.read()
match = re.search(r"at \[(-?[0-9]+), ~, (-?[0-9]+)\]", text)
if not match:
    raise SystemExit(f"cannot parse the locate reply: {text!r}")
print(match.group(1), match.group(2))')"
# One structure set starts one structure per chunk: the next chunk east is
# not a site, so the box is empty before /place and holds only the template.
SX=$((SITE_X + 16))
SZ=$SITE_Z
echo "located site $SITE_X $SITE_Z; placing in the neighbouring chunk $SX $SZ"

ctl command "forceload add $((SX - 32)) $((SZ - 32)) $((SX + 64)) $((SZ + 64))" >/dev/null
ctl command "tp @s $((SX + 4)).5 160 $((SZ + 4)).5" >/dev/null
ctl wait-ready 240 >/dev/null
ctl wait 40 >/dev/null
DIM=$(ctl state | jq -r '.dimension')
[ "$DIM" = minecraft:overworld ] || fail "the player is in $DIM, not the Overworld"
echo "player in $DIM at $(ctl state | jq -c '.player.position'), chunks settled"

# A chunky box around the new chunk's corner: only the placed template's
# blocks can appear in it (the located site is the chunk west).
box() { ctl blocks "$1" 0 "$2" "$(( $1 + 7 ))" 200 "$(( $2 + 7 ))"; }
box_counts() { box "$1" "$2" | jq -c '.counts // {}'; }
count_of() { jq -r --arg b "$1" '.[$b] // 0'; }

BEFORE=$(box_counts "$SX" "$SZ")
echo "before: $BEFORE"
[ "$(echo "$BEFORE" | count_of minecraft:water_cauldron)" = 0 ] \
    || fail "the placement box already holds a water cauldron before /place"

say "placement: /place structure mvs:oak_well at $SX 100 $SZ"
PLACED=$(ctl command "place structure mvs:oak_well $SX 100 $SZ" | chat)
echo "reply: $PLACED"
case "$PLACED" in
    Generated\ structure\ \"mvs:oak_well\"*) ;;
    *) fail "mvs:oak_well did not place: $PLACED" ;;
esac
ctl wait 5 >/dev/null
AFTER=$(box_counts "$SX" "$SZ")
echo "after: $AFTER"

# The box itself lists each non-air block with its position, so the read-back
# needs no second search (and cannot pick the neighbouring natural well).
AFTER_BLOCKS=$(box "$SX" "$SZ" | jq -c '.blocks')
for block in minecraft:water_cauldron minecraft:grindstone minecraft:iron_chain \
             minecraft:cobblestone_wall minecraft:lantern minecraft:dirt_path; do
    got=$(echo "$AFTER" | count_of "$block")
    [ "$got" -ge 1 ] || fail "the placed oak well has no $block ($got)"
    pos=$(echo "$AFTER_BLOCKS" | jq -c --arg b "$block" '[.[] | select(.[3] | startswith($b))][0] | .[0:3]')
    [ "$pos" != null ] || fail "no $block of the placed well is inside the box"
    read -r pxx pyy pzz <<<"$(echo "$pos" | jq -r '.[0], .[1], .[2]' | tr '\n' ' ')"
    read_back=$(ctl block "$pxx" "$pyy" "$pzz" | jq -r '.block')
    echo "ctl block $pxx $pyy $pzz -> $read_back"
    [ "$read_back" = "$block" ] || fail "$block at $pxx $pyy $pzz reads $read_back"
done
echo "oak well blocks read back at their own positions (water cauldron, grindstone, iron chain, cobblestone wall, lantern, dirt path)"

say "placement: mvs:acacia_well uses its own template"
AX=$((SX + 16))
APLACED=$(ctl command "place structure mvs:acacia_well $AX 100 $SZ" | chat)
echo "reply: $APLACED"
case "$APLACED" in
    Generated\ structure\ \"mvs:acacia_well\"*) ;;
    *) fail "mvs:acacia_well did not place: $APLACED" ;;
esac
ctl wait 5 >/dev/null
ACACIA=$(box_counts "$AX" "$SZ")
echo "acacia box: $ACACIA"
[ "$(echo "$ACACIA" | count_of minecraft:red_sandstone_wall)" -ge 1 ] \
    || fail "the acacia well has no red_sandstone_wall"
[ "$(echo "$ACACIA" | count_of minecraft:acacia_fence)" -ge 1 ] \
    || fail "the acacia well has no acacia_fence"
[ "$(echo "$ACACIA" | count_of minecraft:cobblestone_wall)" = 0 ] \
    || fail "the acacia template holds a cobblestone wall (the oak template's block)"
echo "the acacia well is the acacia template (red_sandstone_wall, acacia_fence, no cobblestone wall)"

say "loot: a placed barrel rolls the carried mvs loot table"
HX=$((SX + 48))
# Stand in the chunk before placing: a structure placed in a chunk the client
# has not received yet is lost by the chunk data that arrives after it (the
# mcwpaths arena quirk), so the read-back would miss every block.
ctl tp "$((HX + 4)).5" 150 "$((SZ + 4)).5" >/dev/null
ctl wait-ready 240 >/dev/null
ctl wait 20 >/dev/null
LOOT=$(ctl command "place structure mvs:cart $HX 100 $SZ" | chat)
echo "reply: $LOOT"
case "$LOOT" in
    Generated\ structure\ \"mvs:cart\"*) ;;
    *) fail "mvs:cart did not place: $LOOT" ;;
esac
# The barrel can sit below the surface (the cart has no terrain check):
# read the whole column of the placed chunk.
ctl wait 5 >/dev/null
HAY=$(box "$HX" "$SZ")
echo "cart box: $(echo "$HAY" | jq -c '.counts // {}')"
BARREL=$(echo "$HAY" | jq -c '[.blocks[] | select(.[3] | startswith("minecraft:barrel"))][0] | .[0:3]')
[ "$BARREL" != null ] || fail "the placed cart has no barrel"
read -r bx by bz <<<"$(echo "$BARREL" | jq -r '.[0], .[1], .[2]' | tr '\n' ' ')"
TABLE=$(ctl command "data get block $bx $by $bz LootTable" | chat)
echo "data get block $bx $by $bz LootTable -> $TABLE"
case "$TABLE" in
    *"mvs:cart"*) ;;
    *) fail "the placed cart barrel does not name the carried mvs:cart loot table: $TABLE" ;;
esac
# A player opening the barrel unpacks its table: stand in reach first, then
# read the slots (the direct ctl container read alone does not unpack loot at
# this pin, which is what the 1d63e0a run had already unpacked at placement).
ctl tp "$((bx + 2)).5" "$((by + 1))" "$((bz + 2)).5" >/dev/null
ctl wait-ready 120 >/dev/null
ctl wait 10 >/dev/null
OPENED=$(ctl interact "$bx" "$by" "$bz" 2>&1 | head -c 400 || true)
echo "interact $bx $by $bz -> $OPENED"
ctl wait 5 >/dev/null
ITEMS=$(ctl container "$bx" "$by" "$bz" | jq '[.slots[] | select(. != null)] | length')
echo "ctl container $bx $by $bz -> $ITEMS item stack(s) after the player opened it"
ctl close >/dev/null 2>&1 || true
[ "$ITEMS" -ge 1 ] || fail "the barrel's mvs loot table rolled nothing"
echo "the barrel rolled $ITEMS stack(s) from the carried mvs:cart loot table once a player opened it"

say "controls: unknown id refused, vanilla igloo places"
IGX=$((SX + 32))
ctl tp "$((IGX + 4)).5" 150 "$((SZ + 4)).5" >/dev/null
ctl wait-ready 240 >/dev/null
ctl wait 20 >/dev/null
BAD=$(ctl command "place structure mvs:not_a_structure $SX 100 $SZ" | chat)
echo "reply: $BAD"
case "$BAD" in
    *"no structure with type"*) ;;
    *) fail "an unknown structure id was accepted: $BAD" ;;
esac
[ "$(box_counts "$SX" "$SZ" | count_of minecraft:water_cauldron)" -ge 1 ] \
    || fail "the unknown-id command removed the placed well"
IGLOO=$(ctl command "place structure minecraft:igloo $IGX 100 $SZ" | chat)
echo "reply: $IGLOO"
case "$IGLOO" in
    Generated\ structure\ \"minecraft:igloo\"*) ;;
    *) fail "the vanilla igloo control did not place: $IGLOO" ;;
esac
ctl wait 5 >/dev/null
IGCOUNT=$(box "$IGX" "$SZ" | jq -r '.counts["minecraft:snow_block"] // 0')
echo "vanilla igloo: $IGCOUNT snow blocks in its chunk"
[ "$IGCOUNT" -ge 1 ] || fail "the vanilla igloo control placed no snow blocks"

say "log: no mvs worldgen warning (missing template, unknown pool, refused structure)"
ctl logs --lines 6000 > "$SCRATCH/game.log" 2>/dev/null || true
if grep -iE "mvs.*(missing|unknown|refus|failed|unsupported)" "$SCRATCH/game.log" | grep -vi "no sounds"; then
    fail "the log reports a worldgen problem for mvs"
fi
echo "the log has no mvs worldgen problem"

# ---------------------------------------------------------------- vision
# A frame of the placed oak well, read back against the parsed box above. It
# is part of this same run (never a separate rebuild), written into SHOT_DIR
# so the hosted workflow uploads it as e2e-shots-<runid>.
if [ -n "${SHOT_DIR:-}" ]; then
    say "vision: frame of the placed oak well"
    mkdir -p "$SHOT_DIR"
    MINY=$(echo "$AFTER_BLOCKS" | jq '[.[] | select(.[3] | test("^(minecraft:water_cauldron|minecraft:grindstone|minecraft:iron_chain|minecraft:cobblestone_wall|minecraft:lantern|minecraft:dirt_path)$")) | .[1]] | min')
    MAXY=$(echo "$AFTER_BLOCKS" | jq '[.[] | select(.[3] | test("^(minecraft:water_cauldron|minecraft:grindstone|minecraft:iron_chain|minecraft:cobblestone_wall|minecraft:lantern|minecraft:dirt_path)$")) | .[1]] | max')
    ctl command "tp @s $((SX + 4)).5 $((MAXY + 3)) $((SZ + 16)).5 180 25" >/dev/null
    ctl wait-ready 120 >/dev/null
    ctl wait 20 >/dev/null
    SHOT="$SHOT_DIR/mvs-oak-well-negative${NEGATIVE}.png"
    if ctl screenshot "$SHOT"; then
        [ -s "$SHOT" ] || fail "the screenshot wrote no frame: $SHOT"
        echo "screenshot: $SHOT ($(stat -c %s "$SHOT") B), well y $MINY..$MAXY"
    else
        echo "VISUAL: ctl screenshot failed on this run; no frame to read" >&2
    fi
fi

# ---------------------------------------------------------------- NEGATIVE
if [ "$NEGATIVE" = 1 ]; then
    say "NEGATIVE: a deliberately false assertion must fail the run"
    got=$(box_counts "$SX" "$SZ" | count_of minecraft:water_cauldron)
    echo "the placed oak well has $got water cauldron(s); this run asserts 0"
    [ "$got" = 0 ] || fail "NEGATIVE run: the false assertion (0 water cauldrons) failed the run, as required"
    echo "NEGATIVE run did not fail: the assertion is vacuous" >&2
    exit 2
fi

echo "PASS: mvs:house, mvs:oak_well, mvs:cherry_tree and the Nether's mvs:nether_well locate from their carried structure sets; /place structure puts the oak well's water cauldron, grindstone, iron chain, cobblestone wall, lantern and dirt path in a fixed chunk (empty before), the acacia well its own acacia template and a cart barrel that names its carried mvs:cart loot table, which gives items in game; an unknown id is refused and a vanilla igloo places; the log has no mvs worldgen warning"
exit 0
