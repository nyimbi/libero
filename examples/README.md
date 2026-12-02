# Examples

Two small dialogs, `turnstile/turnstile.l` (a coin-operated turnstile with a
defaults state) and `subcall/subcall.l` (a subdialog using `Dialog-Call` and
`Dialog-Return`). `run.sh` lints each one, exports it in all four formats
and generates the Python target with `-animate`, and runs it with the events
listed in `LR_SCRIPT` (fed by `tests/templates/py.tpl`):

    examples/run.sh              # uses src/lr
    examples/run.sh /path/to/lr

Try the pieces by hand, from a copy of a dialog:

    lr -lint turnstile
    lr -export=mermaid turnstile        # writes turnstile.mmd
    lr -schema=lrschema.go -source=turnstile turnstile

The legacy C examples are in `pub/example/*.zip`.
