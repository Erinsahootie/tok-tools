#!/bin/sh
# Build tokpack, tokindex, tokdigest (written in Tok).
# Default: Python compiler. --selfhost: build the self-hosted Tok
# compiler first, then compile the tools with it (assembly-only,
# so clang does assemble+link; libc is linked for extern fn).
set -eu
cd "$(dirname "$0")"
ROOT=${TOK_LANG:-../tok-lang}
if [ "${1:-}" = "--selfhost" ]; then
    echo "stage 0: tokc.py compiles tokc.tok"
    python3 "$ROOT/tokc.py" "$ROOT/tokc.tok" --target x86_64 \
        --elf -o /tmp/tokc-stage0.elf
    echo "stage 1: self-hosted compiler compiles tokc.tok"
    /tmp/tokc-stage0.elf "$ROOT/tokc.tok" --target x86_64 \
        -o /tmp/tokc-stage1.s
    clang -c /tmp/tokc-stage1.s -o /tmp/tokc-stage1.o
    ld -o /tmp/tokc-stage1.elf /tmp/tokc-stage1.o
    for t in pack index digest; do
        echo "self-hosted compiler compiles $t.tok"
        /tmp/tokc-stage1.elf "$t.tok" --target x86_64 -o "/tmp/tok-$t.s"
        clang -c "/tmp/tok-$t.s" -o "/tmp/tok-$t.o"
        case "$t" in
            pack)   out=tokpack ;;
            index)  out=tokindex ;;
            digest) out=tokdigest ;;
        esac
        clang "/tmp/tok-$t.o" -o "$out"
    done
else
    python3 "$ROOT/tokc.py" pack.tok   --target x86_64 --elf -o /tmp/tokpack.elf
    cp /tmp/tokpack.elf tokpack
    python3 "$ROOT/tokc.py" index.tok  --target x86_64 --elf -o /tmp/tokindex.elf
    cp /tmp/tokindex.elf tokindex
    python3 "$ROOT/tokc.py" digest.tok --target x86_64 --elf -o /tmp/tokdigest.elf
    cp /tmp/tokdigest.elf tokdigest
fi
echo "built ./tokpack ./tokindex ./tokdigest"
