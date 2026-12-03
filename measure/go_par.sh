#!/bin/bash
# go_par.sh TAG DISC CAP DISPLAY CORES ROUTE.py [route args...] : go_native.sh with a caller-chosen private display
# and core set, so three measurement games can run side by side (each drv_native run dir is emu/<TAG>).
set -uo pipefail
E=/media/noah/Storage/2K5-project/b81-rehearsal/emu
S=/tmp/w2
TAG="$1"; DISC="$2"; CAP="$3"; DISP="$4"; CORES="$5"; ROUTE="$6"; shift 6
mkdir -p "$S/evidence"
export RG3_ID="rh$TAG" RG7_MEM=128 EMU1_CAP_S=$CAP OMP_THREAD_LIMIT=1 LP_NUM_THREADS=2
export EMU1_SHOTS_DIR="$S/evidence/shots-$TAG"
unset DISPLAY
rm -rf "$E/emu/$TAG" "$E/drv$RG3_ID.sock"
taskset -c "$CORES" nice -n 10 python3 -u "$S/drv_native.py" serve --name "$TAG" --disc "$DISC" --display "$DISP" \
  > "$S/evidence/$TAG-session.log" 2>&1 &
SVC=$!
for i in $(seq 1 300); do [ -S "$E/drv$RG3_ID.sock" ] && break; kill -0 "$SVC" 2>/dev/null || break; sleep 1; done
if [ -S "$E/drv$RG3_ID.sock" ]; then
  timeout $((CAP - 40)) taskset -c "$CORES" python3 -u "$ROUTE" "$TAG" "$@" > "$S/evidence/$TAG-route.log" 2>&1; RC=$?
  python3 "$S/drv_native.py" cmd '{"op":"stop"}' > /dev/null 2>&1
else RC=97; fi
wait "$SVC" 2>/dev/null
echo "EMU_EXIT $RC" >> "$S/evidence/$TAG-route.log"
exit $RC
