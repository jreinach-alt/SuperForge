#!/usr/bin/env bash
# SuperForge FX. SPDX-License-Identifier: GPL-2.0-or-later
# Builds the emulator core that has the SuperForge FX chip: a pinned Mesen2, this
# repository's lockstep patches (vendor/mesen_patches), and the chip (mesen/).
#
#   make sffx-core                          the same, from the repository's root
#   bash vendor/sffx_chip/build.sh [DST]    DST: the source tree, default /tmp/Mesen2-sffx
#   bash vendor/sffx_chip/build.sh --if-needed    nothing, when a core of these sources exists
#   JOBS=n                                  compile jobs, default: one a processor
#
# The core is copied to tools/Mesen/MesenCore-sffx.so (not tracked), where
# vendor/sffx_core.py finds it after /tmp was wiped. Run it again after a change to
# mesen/src or to a .patch, or after a `git pull`: only what changed is compiled.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
LOCK="$ROOT/vendor/mesen_patches"
IF_NEEDED=0
if [ "${1:-}" = --if-needed ]; then IF_NEEDED=1; shift; fi
DST="$(realpath -m "${1:-/tmp/Mesen2-sffx}")"
UPSTREAM=b9fa69ddc6d0a331fb103fdb5eef6904305703c2   # SourMesen/Mesen2
SO="$DST/InteropDLL/obj.linux-x64/MesenCore.so"
CACHE="$ROOT/tools/Mesen/MesenCore-sffx.so"
# what a core was built from, written beside it
SOURCES="$(cat "$HERE"/mesen/src/* "$HERE/mesen/sfx_core_edits.patch" "$HERE/gp/default.gp" "$HERE/tools/gpasm.py" \
    "$LOCK"/Lockstep* "$LOCK/lockstep_core_edits.patch" | sha256sum | cut -c1-64)"
if [ $IF_NEEDED = 1 ]; then
    for so in "$SO" "$CACHE"; do
        if [ -f "$so" ] && [ "$(cat "$so.sources" 2>/dev/null)" = "$SOURCES" ]; then
            echo "OK: $so is built from these sources"; exit 0
        fi
    done
fi

if [ ! -e "$DST/.git" ]; then
    echo "Fetching Mesen2 at ${UPSTREAM:0:10} into $DST ..."
    mkdir -p "$DST"
    git -C "$DST" init -q
    git -C "$DST" remote add origin https://github.com/SourMesen/Mesen2.git
fi
if ! git -C "$DST" rev-parse -q --verify HEAD >/dev/null; then
    git -C "$DST" fetch -q --depth 1 origin "$UPSTREAM"
    git -C "$DST" checkout -q FETCH_HEAD
fi
[ "$(git -C "$DST" rev-parse HEAD)" = "$UPSTREAM" ] || { echo "ERROR: $DST is not Mesen2 at $UPSTREAM" >&2; exit 1; }

# Which patches the tree has is written into it when both are in. A tree with others, from an
# earlier version of this repository or a run that was cut off, gets Mesen2's own files back first:
# it would build without a complaint and not know today's cartridges.
PATCHES="$(cat "$LOCK/lockstep_core_edits.patch" "$HERE/mesen/sfx_core_edits.patch" | sha256sum | cut -c1-64)"
if [ "$(cat "$DST/.sffx_patches" 2>/dev/null)" != "$PATCHES" ]; then
    if ! git -C "$DST" diff --quiet; then
        echo "$DST was patched by another version of these files: patching it again from Mesen2's own ..."
        rm -f "$DST/.sffx_patches"
        git -C "$DST" checkout -q -- .
    fi
    (cd "$DST" && patch -p1 --no-backup-if-mismatch) < "$LOCK/lockstep_core_edits.patch"
    (cd "$DST" && patch -p1 --no-backup-if-mismatch) < "$HERE/mesen/sfx_core_edits.patch"
    echo "$PATCHES" >"$DST/.sffx_patches"
fi

put() { cmp -s "$1" "$2/$(basename "$1")" || cp "$1" "$2/"; }     # untouched files are not compiled again
put "$LOCK/LockstepSync.h" "$DST/Core/Debugger"
put "$LOCK/LockstepApiWrapper.cpp" "$DST/InteropDLL"
SFX="$DST/Core/SNES/Coprocessors/Sfx"
mkdir -p "$SFX"
for f in "$HERE"/mesen/src/*; do put "$f" "$SFX"; done
python3 "$HERE/mesen/gen_default.py" "$SFX/SfxDefaultGp.inc"

GCC=""; command -v clang++ >/dev/null || GCC="USE_GCC=true"      # Mesen2 builds with either
echo "Compiling (a cold build takes minutes; later ones only compile what changed) ..."
(cd "$DST" && make core $GCC -j"${JOBS:-$(nproc)}" >"$DST/build.log" 2>&1) || {
    tail -30 "$DST/build.log" >&2; echo "ERROR: the build failed; the whole log is $DST/build.log" >&2; exit 1; }

grep -qF 'SuperForge FX (cart type $F4)' "$SO" || { echo "ERROR: $SO does not contain the chip" >&2; exit 1; }
echo "$SOURCES" >"$SO.sources"
mkdir -p "$ROOT/tools/Mesen"
cp "$SO" "$CACHE" && cp "$SO.sources" "$CACHE.sources"
cat <<EOF
OK: the core with the SuperForge FX chip is $SO
    (a copy: tools/Mesen/MesenCore-sffx.so)
Licence: this core is Mesen2 combined with the files of vendor/sffx_chip. As a whole it is
under the GNU GPL, version 3. If you pass it on, pass on its source under the same terms.
Games made with this repository are not affected: they contain nothing of it.
EOF
