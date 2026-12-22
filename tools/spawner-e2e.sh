#!/usr/bin/env bash
# In-game proof of the carried `horizon:spawner_mobs` processor family (8 of
# the jar's 13 processor lists).  Content/data tier: a data-tier port's
# behaviour is worldgen, so the assertion reads the spawner NBT that the
# structure generator wrote from the carried data, with the vanilla
# `/data get block` command driven through horizon-ctl.
#
# Modes:
#   default        locate a naturally generated mvs:small_pillager_tower, find
#                  its spawner, and assert the mob id and the six timing fields
#                  the carry took from moogs_structures:spawner_randomizing_processor.
#                  PASS + EXIT:0.
#   CONTROL_FAIL=1 the same positive assertion on the unmodded game (no
#                  --dev-mod): the structure id is unknown, so the run MUST
#                  fail.  This is the red in-game leg against the bare game.
#   SELFTEST=1     the same game, then a deliberately false mob-id assertion;
#                  the run MUST fail.
set -euo pipefail

CLONE=/home/adlf/Desktop/all_the_mods_10_rust_rewrite
PORT=$CLONE/ports/mvs
SHARED=${SHARED:-$CLONE/ports/_shared/bin/horizon-1d63e0a5}
CTL=${CTL:-$SHARED/horizon-ctl}
GAME=${GAME:-$SHARED/horizon-client}
RES=${RES:-${HORIZON_RES:-/home/adlf/.cache/horizon-e2e/root/data/horizon-launcher/versions/nightly-2026-11-20-0a875da/.local/horizon-client/26.3}}
SOCK=${SOCK:-/tmp/opencode/mvs-spawner-e2e.sock}
CONTROL_FAIL=${CONTROL_FAIL:-0}
SELFTEST=${SELFTEST:-0}
SEED=${SEED:-20261105}
ID=mvs
STRUCT=small_pillager_tower

[ -x "$CTL" ] || { echo "missing horizon-ctl: $CTL" >&2; exit 1; }
[ -x "$GAME" ] || { echo "missing horizon-client: $GAME" >&2; exit 1; }
[ -d "$RES/assets" ] || { echo "missing prepared resources: $RES" >&2; exit 1; }

say() { echo "== $* =="; }
fail() { echo "FAIL: $*" >&2; exit 1; }
ctl() { "$CTL" --socket "$SOCK" "$@"; }
chat() { jq -r '.chat[0] // ""'; }

mkdir -p "$PORT/target"
SCRATCH=$(mktemp -d "$PORT/target/mvs-spawner-e2e.XXXXXX")
export HORIZON_HOME=$SCRATCH/game HORIZON_LAUNCHER_HOME=$SCRATCH/launcher
export XDG_DATA_HOME=$SCRATCH/data XDG_CONFIG_HOME=$SCRATCH/config HORIZON_NO_AUDIO=1
mkdir -p "$(dirname "$SOCK")"; rm -f "$SOCK"; cd "$SCRATCH"

DEV_ARGS=(--dev-mod "$PORT/content")
if [ "$CONTROL_FAIL" = 1 ]; then
    DEV_ARGS=()
    echo "control: no --dev-mod, so the carried content is absent"
fi

cleanup() {
    rc=$?
    ctl quit >/dev/null 2>&1 || true
    sleep 1
    rm -rf "$SCRATCH" || true
    echo "EXIT:$rc"
}
trap cleanup EXIT

say "launch (offscreen, creative, Overworld, ${DEV_ARGS[*]:-no dev mod})"
if ! "$CTL" --socket "$SOCK" launch \
    --game "$GAME" --world MvsSpawnerE2E --seed "$SEED" --creative --offscreen --wait \
    --game-dir "$SCRATCH/game" --resources "$RES" "${DEV_ARGS[@]}" > "$SCRATCH/launch.json"; then
    echo "launch reply: $(cat "$SCRATCH/launch.json" 2>/dev/null)" >&2
    fail "the game did not launch"
fi
jq -c '{dimension, creative, game: .launch.game, ok: .launch.ok}' "$SCRATCH/launch.json"
# A fresh world's first `wait-ready` can be slow while other game legs run;
# fall back to a bounded tick wait rather than failing the harness before the
# assertion (probe5 died here; probe6's tolerant wait reached the spawner).
ctl wait-ready 240 >/dev/null || ctl wait 100 >/dev/null || true
if [ "$CONTROL_FAIL" = 0 ]; then
    if ctl logs --lines 6000 2>/dev/null | grep -q "content mods not loaded"; then
        fail "the content mod did not load"
    fi
    ctl logs --lines 6000 | grep -q "content from 1 mod(s)" \
        || fail "the log does not report one loaded content mod"
    echo "content mod loaded (no 'content mods not loaded')"
fi

say "locate a naturally generated $ID:$STRUCT"
LOC=$(ctl command "locate structure $ID:$STRUCT" | chat)
echo "locate $ID:$STRUCT -> $LOC"
case "$LOC" in
    "The nearest $ID:$STRUCT is at ["*) ;;
    *) fail "$ID:$STRUCT does not start from its carried structure set: $LOC" ;;
esac
read -r SX SZ <<<"$(echo "$LOC" | python3 -c '
import re, sys
m = re.search(r"at \[(-?[0-9]+), ~, (-?[0-9]+)\]", sys.stdin.read())
if not m:
    raise SystemExit(f"cannot parse the locate reply")
print(m.group(1), m.group(2))')"

say "load and visit the generated site"
ctl command "forceload add $((SX-32)) $((SZ-32)) $((SX+32)) $((SZ+32))" >/dev/null || true
ctl tp "$((SX+4)).5" 160 "$((SZ+4)).5" >/dev/null || true
# The located tower is ~3.2 km away: `wait-ready` after that teleport timed out
# in probe5 under load. A bounded tick wait is enough for the forceloaded
# chunks to arrive, and the block scan below fails loudly if they did not.
ctl wait 120 >/dev/null || true

say "find the spawner the carried processor wrote"
# The site is ~3.2 km away. Under load the forceloaded chunks can still be
# arriving when the first scan runs (the SELFTEST leg died here before reaching
# its assertion), so wait for the *game state*, with bounded retries, rather
# than relying on one fixed tick wait. The assertion below is unchanged.
find_spawner() {
    local dx dz BX BZ P
    for dx in 0 -8 8 -16 16; do
        for dz in 0 -8 8 -16 16; do
            BX=$((SX+dx)); BZ=$((SZ+dz))
            ctl blocks "$BX" 0 "$BZ" "$((BX+7))" 200 "$((BZ+7))" > "$SCRATCH/b.json" 2>/dev/null || continue
            P=$(jq -r '[.blocks[]? | select(.[3] | startswith("minecraft:spawner")) | "\(.[0]) \(.[1]) \(.[2])"][0] // empty' "$SCRATCH/b.json" 2>/dev/null || true)
            if [ -n "$P" ]; then echo "$P"; return 0; fi
        done
    done
    return 1
}
POS=""
for attempt in 1 2 3 4; do
    if POS=$(find_spawner); then
        echo "spawner at $POS (chunk-load attempt $attempt)"
        break
    fi
    echo "no spawner loaded yet (attempt $attempt); waiting for the site's chunks"
    ctl wait 120 >/dev/null || true
done
[ -n "$POS" ] || fail "no spawner was written into the generated $ID:$STRUCT"
read -r bx by bz <<<"$POS"
[ "$(ctl block "$bx" "$by" "$bz" | jq -r '.block')" = minecraft:spawner ] \
    || fail "the found position $POS is not a spawner"

say "read the spawner NBT with the vanilla /data get block command"
MOB=$(ctl command "data get block $bx $by $bz SpawnData.entity.id" | jq -c '.chat')
echo "data get block $bx $by $bz SpawnData.entity.id -> $MOB"
case "$MOB" in
    *minecraft:pillager*) echo "the carried mvs:spawners/pillager processor picked a pillager" ;;
    *) fail "the spawner's mob is not minecraft:pillager: $MOB" ;;
esac

for pair in SpawnCount:4 MaxNearbyEntities:6 RequiredPlayerRange:16 SpawnRange:4 MinSpawnDelay:200 MaxSpawnDelay:800; do
    key=${pair%%:*}; want=${pair##*:}
    reply=$(ctl command "data get block $bx $by $bz $key" | jq -c '.chat')
    echo "data get block $bx $by $bz $key -> $reply"
    case "$reply" in
        *"block data: $want"*) ;;
        *) fail "$key is not $want in the written spawner: $reply" ;;
    esac
done
echo "all six spawner fields match the carried processor (min/max delay, count, nearby, player range, spawn range)"

if [ "$SELFTEST" = 1 ]; then
    say "SELFTEST: a deliberately false mob-id assertion must fail the run"
    echo "the spawner's mob is $MOB; this run asserts minecraft:zombie"
    case "$MOB" in
        *minecraft:zombie*) echo "SELFTEST run did not fail: the assertion is vacuous" >&2; exit 2 ;;
        *) fail "SELFTEST run: the false assertion (minecraft:zombie) failed the run, as required" ;;
    esac
fi

say "log: no mvs worldgen warning"
ctl logs --lines 8000 > "$SCRATCH/game.log" 2>/dev/null || true
if grep -iE "mvs.*(missing|unknown|refus|failed|unsupported)" "$SCRATCH/game.log" | grep -vi "no sounds"; then
    fail "the log reports a worldgen problem for mvs"
fi
echo "the log has no mvs worldgen problem"

echo "PASS: a naturally generated mvs:small_pillager_tower carries a spawner whose SpawnData.entity.id is minecraft:pillager and whose SpawnCount=4, MaxNearbyEntities=6, RequiredPlayerRange=16, SpawnRange=4, MinSpawnDelay=200 and MaxSpawnDelay=800 come from the carried mvs:spawners/pillager horizon:spawner_mobs processor; the log has no mvs worldgen warning"
exit 0
