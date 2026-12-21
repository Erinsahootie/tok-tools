#!/bin/sh
# Build the Tok AI tools (written in Tok): tokpack, tokindex,
# tokdigest, tokpatch, tokproof, tokbrief, tokdiag, tokjanitor,
# tokloop, tokweb, tokfmt, toklint, tokdeps, tokbench, tokdoc, toksemdiff,
# tokjson, tokpin, tokdedup, tokread, tokskel, tokslice, tokgrep,
# tokcount, tokstate.
# Default: Python compiler. --selfhost: build the self-hosted Tok
# compiler first, then compile the tools with it (assembly-only,
# so clang does assemble+link; libc is linked for extern fn).
set -eu
cd "$(dirname "$0")"
ROOT=${TOK_LANG:-../tok-lang}
TOOLS="pack:tokpack index:tokindex digest:tokdigest patch:tokpatch proof:tokproof brief:tokbrief diag:tokdiag janitor:tokjanitor loop:tokloop web:tokweb fmt:tokfmt lint:toklint deps:tokdeps bench:tokbench doc:tokdoc semdiff:toksemdiff json:tokjson pin:tokpin dedup:tokdedup read:tokread skel:tokskel slice:tokslice grep:tokgrep count:tokcount state:tokstate"
if [ "${1:-}" = "--selfhost" ]; then
    echo "stage 0: tokc.py compiles tokc.tok"
    python3 "$ROOT/tokc.py" "$ROOT/tokc.tok" --target x86_64 \
        --elf -o /tmp/tokc-stage0.elf
    echo "stage 1: self-hosted compiler compiles tokc.tok"
    /tmp/tokc-stage0.elf "$ROOT/tokc.tok" --target x86_64 \
        -o /tmp/tokc-stage1.s
    clang -c /tmp/tokc-stage1.s -o /tmp/tokc-stage1.o
    ld -o /tmp/tokc-stage1.elf /tmp/tokc-stage1.o
    for pair in $TOOLS; do
        t=${pair%%:*}; out=${pair##*:}
        echo "self-hosted compiler compiles $t.tok"
        /tmp/tokc-stage1.elf "$t.tok" --target x86_64 -o "/tmp/tok-$t.s"
        clang -c "/tmp/tok-$t.s" -o "/tmp/tok-$t.o"
        # no extern fn -> _start, static, link with ld alone;
        # extern tools get main and need libc (tokdiag has none)
        if grep -q '^_start:' "/tmp/tok-$t.s"; then
            ld "/tmp/tok-$t.o" -o "$out"
        else
            clang "/tmp/tok-$t.o" -o "$out"
        fi
    done
else
    for pair in $TOOLS; do
        t=${pair%%:*}; out=${pair##*:}
        python3 "$ROOT/tokc.py" "$t.tok" --target x86_64 --elf -o "/tmp/$out.elf"
        cp "/tmp/$out.elf" "$out"
    done
fi
echo "built ./tokpack ./tokindex ./tokdigest ./tokpatch ./tokproof ./tokbrief ./tokdiag ./tokjanitor ./tokloop ./tokweb ./tokfmt ./toklint ./tokdeps ./tokbench ./tokdoc ./toksemdiff ./tokjson ./tokpin ./tokdedup ./tokread ./tokskel ./tokslice ./tokgrep ./tokcount ./tokstate"
