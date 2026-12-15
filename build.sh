#!/bin/sh
# NekoAwake.exe をビルドする (Linux / macOS / Windows いずれでも可)
#   必要なもの: Python 3 と  pip install ziglang cairocffi pillow
#   Windows 上の MinGW でビルドする場合は  windres res/app.rc -O coff -o app_res.o  を使う
set -e
cd "$(dirname "$0")"
mkdir -p build dist

python3 tools/gen_icons.py              # src/frames.h と res/app.ico を作り直す

python3 -m ziglang cc -target x86_64-windows-gnu \
    -Os -s -Wall -Wextra \
    -o dist/NekoAwake.exe src/main.c res/app.rc \
    -Wl,--subsystem,windows \
    -luser32 -lshell32 -lgdi32 -ladvapi32 -lwtsapi32 -lkernel32

ls -l dist/NekoAwake.exe
