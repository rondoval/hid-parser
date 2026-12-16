#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Compiles the library for the Amiga in the build container, object files only, for the
# 68020, 68040 and 68060 at -O2 and -Os, and checks that it calls nothing: the objects may
# refer to no name but the library's own (_hid_...). Needs docker.
#
#   tests/target.sh
set -e
cd "$(dirname "$0")/.."
IMAGE=ghcr.io/rondoval/amiga-build-container:gcc-v16.2
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT

docker run --rm -v "$PWD:/work:ro" -v "$OUT:/out" -u "$(id -u):$(id -g)" "$IMAGE" sh -c '
    set -e
    for cpu in 68020 68040 68060; do
        for level in -O2 -Os; do
            for f in /work/src/*.c; do
                /opt/m68k-amigaos/bin/m68k-amigaos-gcc -m$cpu -std=gnu23 -ffreestanding $level \
                    -Wall -Wextra -Werror -Wconversion -Wsign-conversion -Wshadow \
                    -Wmissing-prototypes -Wstrict-prototypes \
                    -I/work/include -c $f -o /out/$(basename $f .c).o
            done
            outside=$(/opt/m68k-amigaos/bin/m68k-amigaos-nm -u /out/*.o | grep " U " | grep -v " U _hid_" || true)
            if [ -n "$outside" ]; then
                echo "m$cpu $level: the library refers to names outside itself:"
                echo "$outside"
                exit 1
            fi
            echo "m$cpu $level: ok"
        done
    done'
