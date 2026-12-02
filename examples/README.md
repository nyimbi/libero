# Examples

This directory has four kinds of example, from smallest to largest.

| Where | What it is | How to check it |
|-------|-----------|-----------------|
| `turnstile/`, `subcall/` | Two tiny dialogs that show the language: a defaults state, and `Dialog-Call` with `Dialog-Return` | `examples/run.sh` |
| `dialogs/` | Eleven dialogs for state machines in current systems (see its README) | `tests/run.sh` lints them and runs them through the C, Python and Go generators |
| `apps/` | Four complete programs whose modules do real work, including an SMTP server and a payments service (see its README) | `make test` in each directory, or `tests/run.sh` |
| `pub/example/*.zip` | The legacy C examples from the original distribution | not maintained |

## Where to start

Read `turnstile/turnstile.l`, then open it in Libero Studio (`studio/index.html`)
and step through it. Next read one dialog from `dialogs/` that looks like a
system you know, for instance `circuit-breaker.l`. When you want to see how a
dialog becomes a working program, read `apps/README.md`, which explains
each application and why it was chosen.

## The two small dialogs

`turnstile/turnstile.l` is a coin-operated turnstile with a defaults state.
`subcall/subcall.l` is a subdialog using `Dialog-Call` and `Dialog-Return`.
`run.sh` lints each one, exports it in all four formats, generates the Python
target with `-animate`, and runs it with the events listed in `LR_SCRIPT`
(fed by `tests/templates/py.tpl`):

    examples/run.sh              # uses src/lr
    examples/run.sh /path/to/lr

Try the pieces by hand, from a copy of a dialog:

    lr -lint turnstile
    lr -export=mermaid turnstile        # writes turnstile.mmd
    lr -schema=lrschema.go -source=turnstile turnstile
