#!/usr/bin/env bash
# Throwaway probe: can the carried horizon:spawner_mobs data be read back in game?
set -euo pipefail
CLONE=/home/adlf/Desktop/all_the_mods_10_rust_rewrite
PORT=$CLONE/ports/mvs
SHARED=$CLONE/ports/_shared/bin/horizon-1d63e0a5
CTL=$SHARED/horizon-ctl
GAME=$SHARED/horizon-client
RES=${HORIZON_RES:-/home/adlf/.cache/horizon-e2e/root/data/horizon-launcher/versions/nightly-2026-11-20-0a875da/.local/horizon-client/26.3}
SOCK=/tmp/opencode/mvs-spawner-probe.sock

mkdir -p "$PORT/target"
SCRATCH=$(mktemp -d "$PORT/target/mvs-sp-probe.XXXXXX")
export HORIZON_HOME=$SCRATCH/game HORIZON_LAUNCHER_HOME=$SCRATCH/launcher
export XDG_DATA_HOME=$SCRATCH/data XDG_CONFIG_HOME=$SCRATCH/config HORIZON_NO_AUDIO=1
mkdir -p "$(dirname "$SOCK")"; rm -f "$SOCK"; cd "$SCRATCH"

say() { echo "== $* =="; }
ctl() { "$CTL" --socket "$SOCK" "$@"; }
chat() { jq -r '.chat[0] // ""'; }
cleanup() { rc=$?; ctl quit >/dev/null 2>&1 || true; sleep 1; rm -rf "$SCRATCH" || true; echo "EXIT:$rc"; }
trap cleanup EXIT

say "launch with content"
"$CTL" --socket "$SOCK" launch --game "$GAME" --world MvsSpawnerProbe --seed 20261105 \
    --creative --offscreen --wait --game-dir "$SCRATCH/game" --resources "$RES" \
    --dev-mod "$PORT/content" > "$SCRATCH/launch.json"
jq -c '{ok:.launch.ok,dimension,game:.launch.game}' "$SCRATCH/launch.json"
ctl wait-ready 240 >/dev/null

say "locate mvs:small_pillager_tower"
LOC=$(ctl command "locate structure mvs:small_pillager_tower" | chat)
echo "reply: $LOC"
read -r SX SZ <<<"$(echo "$LOC" | python3 -c '
import re,sys
m=re.search(r"at \[(-?[0-9]+), ~, (-?[0-9]+)\]",sys.stdin.read())
print(m.group(1),m.group(2)) if m else (sys.exit(1))')"
echo "coords: $SX $SZ"

say "load and visit the naturally generated site"
ctl command "forceload add $((SX-32)) $((SZ-32)) $((SX+32)) $((SZ+32))" >/dev/null || true
ctl tp "$((SX+4)).5" 160 "$((SZ+4)).5" >/dev/null || true
ctl wait 120 >/dev/null || true

say "find the spawner with 8x201x8 block scans"
POS=""
for dx in 0 -8 8 -16 16; do
    for dz in 0 -8 8 -16 16; do
        BX=$((SX+dx)); BZ=$((SZ+dz))
        ctl blocks "$BX" 0 "$BZ" "$((BX+7))" 200 "$((BZ+7))" > "$SCRATCH/b.json" 2>/dev/null || continue
        P=$(jq -r '[.blocks[]? | select(.[3] | startswith("minecraft:spawner")) | "\(.[0]) \(.[1]) \(.[2])"][0] // empty' "$SCRATCH/b.json" 2>/dev/null || true)
        if [ -n "$P" ]; then POS=$P; echo "spawner at $P (scan offset $dx $dz)"; break 2; fi
    done
done
echo "first pos: $POS"

if [ -n "$POS" ] && [ "$POS" != "null null null" ]; then
  read -r bx by bz <<<"$POS"
  for path in SpawnData.entity.id SpawnCount MaxNearbyEntities RequiredPlayerRange SpawnRange MinSpawnDelay MaxSpawnDelay; do
    echo "data get block $bx $by $bz $path -> $(ctl command "data get block $bx $by $bz $path" | chat)"
  done
fi
say "probe done"
