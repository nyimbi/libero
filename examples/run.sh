#!/bin/sh
# Walk through the analysis and multi-language features on the examples.
# Usage: examples/run.sh [path-to-lr]   (default: src/lr)
HERE=$(cd "$(dirname "$0")" && pwd)
LR=${1:-$HERE/../src/lr}
case $LR in /*) ;; *) LR=$(pwd)/$LR ;; esac
SRC=$(dirname "$LR")
WORK=$(mktemp -d "${TMPDIR:-/tmp}/libero-examples.XXXXXX") || exit 1
SCRIPT_subcall=1,2,0,4
for name in turnstile subcall; do
	eval "script=\${SCRIPT_$name:-0,0,1,3,3,4}"
	cp "$HERE/$name/$name.l" "$WORK/"
	cd "$WORK" || exit 1
	echo "== $name: lint"
	"$LR" -path="$SRC" -lint "$name" </dev/null 2>&1 | grep 'warning' || echo "no findings"
	for fmt in json dot mermaid plantuml; do
		"$LR" -path="$SRC" -export=$fmt "$name" </dev/null >/dev/null 2>&1
	done
	echo "== $name: exports"; ls "$name".json "$name".dot "$name".mmd "$name".puml
	echo "== $name: python trace, scripted events"
	cp "$HERE/../tests/templates/py.tpl" lr_template.tpl
	"$LR" -path="$SRC" -schema=lrschema.py -animate -source="$name" \
		-opt:template=lr_template.tpl "$name" </dev/null >/dev/null 2>&1
	LR_SCRIPT=$script python3 -c "import $name; $name.main()" 2>&1 | head -14
done
echo "== turnstile: one-page view"
python3 "$HERE/../tools/lrview.py" --lr "$LR" "$HERE/turnstile/turnstile.l" -o "$WORK/turnstile.html"
echo "files are in $WORK"
