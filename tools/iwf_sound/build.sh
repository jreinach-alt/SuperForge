#!/bin/sh
# build.sh TAD_COMPILER [OUT_DIR]: samples, project, export, and (with OUT_DIR) the player ROM.
# The compiler must be the one with the project's driver patch: vendor/tad/README.md.
set -e
here=$(cd "$(dirname "$0")" && pwd); root=$here/../..; a=$root/assets/audio_iwf
PYTHONDONTWRITEBYTECODE=1; export PYTHONDONTWRITEBYTECODE OPENBLAS_NUM_THREADS=1
python3 "$here/gen_samples.py" "$a/samples" | tail -1
python3 "$here/gen_songs.py" "$a"
python3 "$here/gen_project.py" "$a"
mkdir -p "$a/export"
"$1" check "$a/iwf.terrificaudio"
"$1" ca65-export --lorom --segment AUDIO_DATA0 -a "$a/export/tad_audio_data.asm" -b "$a/export/tad_audio_data.bin" \
    -i "$a/export/tad_audio_enums.inc" "$a/iwf.terrificaudio"
[ -z "$2" ] && exit 0
mkdir -p "$2"
ca65 -I "$root/vendor/tad" -o "$2/player.o" "$here/player/player.asm"
ca65 --bin-include-dir "$a/export" -o "$2/data.o" "$a/export/tad_audio_data.asm"
ld65 -C "$here/player/player.cfg" -o "$2/player.sfc" "$2/player.o" "$2/data.o"
