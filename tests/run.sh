#!/bin/sh
# Golden-file tests for Libero.  Usage: tests/run.sh path/to/lr [update]
#
# Each case regenerates code from a dialog with one schema into a scratch
# directory, masks the generation timestamp, and diffs against
# tests/golden/<case>/.  "update" rewrites the golden files instead.
#
# The pl and sql schemas look for "$dialog.sql" and "$dialog.d" but write
# "$source.*", so they only work when the dialog file is named after its
# source.  Those cases copy lrcalcd.l to calc.l and pass -source=calc.
# sql also needs -opt:model=procedure or function.
set -u
LR=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
MODE=${2:-check}
if command -v timeout >/dev/null 2>&1; then TMO="timeout 10"; else TMO=; fi
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=$HERE/../src
GOLD=$HERE/golden
LRSAN=; [ -n "${SAN:-}" ] && LRSAN="-fsanitize=address,undefined"
SCRATCH=$(mktemp -d "${TMPDIR:-/tmp}/libero-test.XXXXXX") || exit 2
trap 'rm -r "$SCRATCH"' EXIT

mask() {  # strip dates and times so output is reproducible on any day
	sed -E -e 's/ on +[0-9]+ [A-Za-z]+, +[0-9]{4}, +[0-9]+:[0-9]+/ on DATE/' \
	       -e 's,([0-9]{2}/){2}[0-9]{2},YY/MM/DD,g' "$1"
}

fail=0 ran=0
run_case() {  # name dialog schema [as [extra-option]]
	name=$1 dialog=$2 schema=$3 as=${4:-$2} extra=${5:-}
	work=$SCRATCH/$name
	mkdir -p "$work/out"
	cp "$SRC/$dialog.l" "$work/out/$as.l"
	( cd "$work/out" && "$LR" -path="$SRC" -schema="$schema" $extra "$as" >../log 2>&1 )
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
run_case pl            lrcalcd lrschema.pl  calc "-source=calc"
run_case sql-procedure lrcalcd lrschema.sql calc "-source=calc -opt:model=procedure"
run_case sql-function  lrcalcd lrschema.sql calc "-source=calc -opt:model=function"
run_case py            lrcalcd lrschema.py  calc "-source=calc"
run_case go            lrcalcd lrschema.go  calc "-source=calc"
run_case ts            lrcalcd lrschema.ts  calc "-source=calc"
run_case rs            lrcalcd lrschema.rs  calc "-source=calc"
for d in lrcoded lrevald lrloadd; do
	run_case "$d-c" "$d" lrschema.c
done

# Inputs that once crashed or hung lr: it must exit (any code but a signal
# or timeout) and print no sanitizer report.  Leak detection is off: a fatal
# error ends the run without freeing, which is documented.
for f in "$HERE"/regress/*.l; do
	name=regress-$(basename "$f" .l)
	work=$SCRATCH/$name; mkdir -p "$work"
	cp "$f" "$work/t.l"
	( cd "$work" && ASAN_OPTIONS=detect_leaks=0 $TMO "$LR" -path="$SRC" -schema=lrschema.c -source=t t \
		</dev/null >log 2>&1 )
	rc=$?
	if [ $rc -ge 124 ] || grep -q "Sanitizer\|runtime error\|segment violation" "$work/log"; then
		echo "FAIL $name: rc=$rc"; fail=1
	else
		echo "ok   $name"
	fi
	ran=$((ran + 1))
done

# Analysis modes: -lint must stay quiet on good dialogs, report exactly the
# known findings on a bad one, and exit 3; -export writes each format.
lint_case() {  # name dialog-path expected-rc
	name=lint-$1 dlg=$2 want=$3
	work=$SCRATCH/$name; mkdir -p "$work"; cp "$dlg" "$work/"
	( cd "$work" && "$LR" -path="$SRC" -lint "$(basename "$dlg" .l)" </dev/null >out 2>&1 )
	rc=$?
	grep warning "$work/out" > "$work/warnings"
	if [ "$MODE" = update ] && [ "$want" -eq 3 ]; then
		cp "$work/warnings" "$GOLD/lint-$1.txt"
	fi
	if [ $rc -ne "$want" ]; then
		echo "FAIL $name: exit $rc, wanted $want"; fail=1
	elif [ "$want" -eq 0 ] && [ -s "$work/warnings" ]; then
		echo "FAIL $name: unexpected warnings"; cat "$work/warnings"; fail=1
	elif [ "$want" -eq 3 ] && ! diff "$GOLD/lint-$1.txt" "$work/warnings" >"$work/diff"; then
		echo "FAIL $name"; sed -n '1,8p' "$work/diff"; fail=1
	else
		echo "ok   $name"
	fi
	ran=$((ran + 1))
}
lint_case turnstile "$HERE/dialogs/turnstile.l" 0
lint_case subcall   "$HERE/dialogs/subcall.l"   0
lint_case lrcalcd   "$SRC/lrcalcd.l"            0
lint_case bad       "$HERE/dialogs/bad.l"       3
lint_case deadend   "$HERE/dialogs/deadend.l"   3

for fmt in json dot mermaid plantuml; do
	name=export-$fmt
	work=$SCRATCH/$name; mkdir -p "$work"; cp "$HERE/dialogs/turnstile.l" "$work/"
	( cd "$work" && "$LR" -path="$SRC" -export=$fmt turnstile </dev/null >"$work.log" 2>&1 )
	out=$(ls "$work" | grep -v '\.l$' | head -1)
	if [ -z "$out" ]; then
		echo "FAIL $name: no output"; fail=1
	else
		if [ "$MODE" = update ]; then
			mkdir -p "$GOLD/$name"; cp "$work/$out" "$GOLD/$name/$out"
		fi
		if diff "$GOLD/$name/$out" "$work/$out" >"$work/diff"; then
			echo "ok   $name"
		else
			echo "FAIL $name"; sed -n '1,8p' "$work/diff"; fail=1
		fi
	fi
	ran=$((ran + 1))
done

# Library mode: link liblibero.a, call lr_run repeatedly, survive a fatal error.
work=$SCRATCH/libmode; mkdir -p "$work"; cp "$HERE/dialogs/turnstile.l" "$work/"
if ( cd "$work" && ${CC:-cc} -std=c11 -I"$SRC" -o libmode "$HERE/libmode.c" "$SRC/liblibero.a" \
	$LRSAN && ./libmode "$SRC" turnstile.l ) >"$work/log" 2>&1 && grep -q "libmode ok" "$work/log"; then
	echo "ok   libmode"
else
	tail -5 "$work/log"; echo "FAIL libmode"; fail=1
fi
ran=$((ran + 1))

# make install: the installed lr must find its message file and schemas on PATH
work=$SCRATCH/install; mkdir -p "$work/work"; cp "$HERE/dialogs/turnstile.l" "$work/work/"
if make -C "$SRC" install PREFIX="$work/prefix" >"$work/log" 2>&1 \
&& [ -f "$work/prefix/share/man/man1/lr.1" ] \
&& ( cd "$work/work" && PATH="$work/prefix/bin:$PATH" lr -lint turnstile </dev/null >"$work/run" 2>&1 ) \
&& grep -q "processing 'turnstile.l'" "$work/run"; then
	echo "ok   install"
else
	tail -5 "$work/log"; echo "FAIL install"; fail=1
fi
ran=$((ran + 1))

# The example dialogs: lint clean, and the same cross-target trace check on
# the quick targets (the full target list runs on the three core dialogs above)
for f in "$HERE"/../examples/dialogs/*.l; do
	lint_case "ex-$(basename "$f" .l)" "$f" 0
done
if python3 "$HERE/differential.py" "$LR" --examples c py go > "$SCRATCH/diff_ex.log" 2>&1; then
	echo "ok   differential examples ($(grep -c '^ok' "$SCRATCH/diff_ex.log") checks)"
else
	grep -A4 '^FAIL' "$SCRATCH/diff_ex.log" | head -20; echo "FAIL differential examples"; fail=1
fi
ran=$((ran + 1))

# Full applications: each builds its interpreter from its dialog and runs
# its own tests against real sockets (skipped when the toolchain is missing).
app_case() {  # name tool dir
	if command -v "$2" >/dev/null 2>&1; then
		if make -B -C "$HERE/../examples/apps/$3" test LR="$LR" SRC="$SRC" >"$SCRATCH/app_$1.log" 2>&1; then
			echo "ok   app $1"
		else
			tail -15 "$SCRATCH/app_$1.log"; echo "FAIL app $1"; fail=1
		fi
		ran=$((ran + 1))
	else
		echo "skip app $1 ($2 not found)"
	fi
}
app_case circuit-breaker-go go circuit-breaker-go
app_case device-flow-py python3 device-flow-py
app_case smtp-server-rs rustc smtp-server-rs
app_case payments-py python3 payments-py

# The website: sources rebuild to exactly the committed pages, and every link,
# anchor and image resolves (needs pandoc to rebuild)
if command -v pandoc >/dev/null 2>&1; then
	if python3 "$HERE/site_check.py" > "$SCRATCH/site.log" 2>&1; then
		echo "ok   website ($(tail -1 "$SCRATCH/site.log"))"
	else
		head -10 "$SCRATCH/site.log"; echo "FAIL website"; fail=1
	fi
	ran=$((ran + 1))
else
	echo "skip website (pandoc not found)"
fi

# lrview: one-page HTML from Framer and Graphviz.  Every state must be an
# anchor, every module banner a link target, and each source-linked module
# must link to one.
if command -v perl >/dev/null 2>&1; then
	work=$SCRATCH/view; mkdir -p "$work"
	printf '/*  COUNT COIN  */\nMODULE count_coin (void)\n{\n}\n/*  TALLY INPUT  */\nMODULE tally_input (void)\n{\n}\n' > "$work/turnstile.c"
	if python3 "$HERE/../tools/lrview.py" --lr "$LR" --source "$work/turnstile.c" \
		"$HERE/dialogs/turnstile.l" -o "$work/t.html" >"$work/log" 2>&1 \
	&& [ "$(grep -o 'id="\(afterinit\|locked\|unlocked\|defaults\)"' "$work/t.html" | sort -u | wc -l)" -eq 4 ] \
	&& grep -q 'id="src-countcoin"' "$work/t.html" \
	&& grep -qi 'href="#src-countcoin"' "$work/t.html" \
	&& ! grep -qi 'href="#src-getnextinput"' "$work/t.html" \
	&& { ! command -v dot >/dev/null 2>&1 || grep -q '<svg' "$work/t.html"; }; then
		echo "ok   lrview"
	else
		cat "$work/log"; echo "FAIL lrview"; fail=1
	fi
	ran=$((ran + 1))
fi

# Differential: every target must trace exactly like the reference simulator.
if python3 "$HERE/differential.py" "$LR" > "$SCRATCH/diff.log" 2>&1; then
	echo "ok   differential ($(grep -c '^ok' "$SCRATCH/diff.log") checks)"
else
	grep -A4 '^FAIL' "$SCRATCH/diff.log" | head -20; echo "FAIL differential"; fail=1
fi
ran=$((ran + 1))

# The Python, Go, TypeScript and Rust schemas are also built and executed,
# not just diffed (a language whose toolchain is missing is skipped).
if [ "$MODE" != update ]; then
	if command -v python3 >/dev/null 2>&1; then
		python3 "$HERE/py_runtime.py" "$LR" || fail=1
		python3 "$HERE/lang_runtime.py" "$LR" go ts rs || fail=1
	else
		echo "skip py_runtime and lang_runtime (no python3)"
	fi
fi

# Studio: the core against lr and lrsim.py, and the UI headlessly (needs jsdom)
if command -v node >/dev/null 2>&1; then
	if node "$HERE/studio_test.js" "$LR" >"$SCRATCH/studio.log" 2>&1; then
		echo "ok   studio core ($(tail -1 "$SCRATCH/studio.log"))"
	else
		grep -A3 '^FAIL' "$SCRATCH/studio.log" | head -12; echo "FAIL studio core"; fail=1
	fi
	ran=$((ran + 1))
	if node "$HERE/studio_store_test.js" >"$SCRATCH/studio_store.log" 2>&1; then
		echo "ok   studio store ($(tail -1 "$SCRATCH/studio_store.log"))"
	else
		grep '^FAIL' "$SCRATCH/studio_store.log" | head -5; echo "FAIL studio store"; fail=1
	fi
	ran=$((ran + 1))
	if node -e "require('jsdom')" >/dev/null 2>&1; then
		for t in ui persist tutorial; do
			if node "$HERE/studio_${t}_test.js" "$LR" >"$SCRATCH/studio_$t.log" 2>&1; then
				echo "ok   studio $t ($(tail -1 "$SCRATCH/studio_$t.log"))"
			else
				grep '^FAIL' "$SCRATCH/studio_$t.log" | head -5; echo "FAIL studio $t"; fail=1
			fi
			ran=$((ran + 1))
		done
	else
		echo "skip studio ui (npm install jsdom)"
	fi
fi

[ "$ran" -eq 65 ] || { echo "FAIL: ran $ran cases, expected 65"; fail=1; }
[ $fail -eq 0 ] && echo "all $ran cases passed"
exit $fail
