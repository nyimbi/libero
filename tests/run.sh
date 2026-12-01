#!/bin/sh
# Golden-file tests for Libero.  Usage: tests/run.sh path/to/lr [update]
#
# Each case regenerates code from a dialog with one schema into a scratch
# directory, masks the generation timestamp, and diffs against
# tests/golden/<case>/.  "update" rewrites the golden files instead.
#
# Skipped on purpose (they fail on a clean 2.32 tree, unrelated to the build):
#   pl  - schema expects lrcalcd.d but writes lrcalc.d
#   sql - needs -opt:model and still exits 1
set -u
LR=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
MODE=${2:-check}
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$HERE/../src
GOLD=$HERE/golden
SCRATCH=$(mktemp -d "${TMPDIR:-/tmp}/libero-test.XXXXXX") || exit 2
trap 'rm -r "$SCRATCH"' EXIT

mask() {  # strip the timestamp so output is reproducible
	sed -E 's/ on +[0-9]+ [A-Za-z]+, +[0-9]{4}, +[0-9]+:[0-9]+/ on DATE/' "$1"
}

fail=0 ran=0
run_case() {  # name dialog schema
	name=$1 dialog=$2 schema=$3
	work=$SCRATCH/$name
	mkdir -p "$work/out"
	cp "$SRC/$dialog.l" "$work/out/"
	( cd "$work/out" && "$LR" -path="$SRC" -schema="$schema" "$dialog" >../log 2>&1 )
	rc=$?
	if [ $rc -ne 0 ]; then
		echo "FAIL $name: lr exited $rc"; sed -n '1,8p' "$work/log"; fail=1; return
	fi
	mkdir -p "$work/norm"
	for f in "$work"/out/*; do
		case $f in *.l) continue ;; esac
		mask "$f" > "$work/norm/$(basename "$f")"
	done
	if [ "$(ls "$work/norm" | wc -l)" -eq 0 ]; then
		echo "FAIL $name: no output files"; fail=1; return
	fi
	ran=$((ran + 1))
	if [ "$MODE" = update ]; then
		mkdir -p "$GOLD/$name"
		cp "$work"/norm/* "$GOLD/$name/"
		echo "updated $name"
	elif diff -r "$GOLD/$name" "$work/norm" >"$work/diff" 2>&1; then
		echo "ok   $name"
	else
		echo "FAIL $name"; sed -n '1,12p' "$work/diff"; fail=1
	fi
}

for s in asm awk bsh c cob cpp csh jav ksh mst php rex sh vb; do
	run_case "lrcalcd-$s" lrcalcd "lrschema.$s"
done
for d in lrcoded lrevald lrloadd; do
	run_case "$d-c" "$d" lrschema.c
done

[ "$ran" -eq 17 ] || { echo "FAIL: ran $ran cases, expected 17"; fail=1; }
[ $fail -eq 0 ] && echo "all $ran cases passed"
exit $fail
