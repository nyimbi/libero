# Libero

Libero is a state machine code generation tool from iMatix Corporation
which can generate code in multiple languages (from a template).  It
was originally released in 1991, and updated throughout the 1990s.  The
functionality was later incorporated into other iMatix products, including
iMatix Studio.

This repository contains the last Libero source, binaries,and documentation
released in a stand alone version, retrieved from:

*  http://legacy.imatix.com/pub/libero

*  http://legacy.imatix.com/html/libero

*  http://legacy.imatix.com/pub/tools/lrdoc.zip

on 2016-04-25.

For more information see the [Libero
Documentation](https://imatix-legacy.github.io/libero/).

Originally the *source code* was licensed under the GPL v2, a copy
of which can be found in `src/copying`.

On [2016-04-29 it was also released under the
MPLv2](https://github.com/imatix-legacy/license) ([license
text](https://imatix-legacy.github.io/license/MPLv2.html)), so `libero` can
be used under either GPLv2 or MPLv2.

## Building

On macOS, Linux and the BSDs, with any C compiler:

    cd src && make            # builds ./lr
    make test                 # 36 cases, see tests/run.sh
    make test-san             # same, built with ASan and UBSan
    make install PREFIX=~/.local

`lr` finds `lrmesg.txt` and the `lrschema.*` files through `PATH`, so
`install` puts them beside the binary. The banner prints `v2.30` even for the 2.32 sources: upstream never bumped `LIBERO_VERSION` (the 2.30, 2.31 and 2.32 tarballs all carry it). From a source checkout, run it
with `-path=.` from `src`.

The `pl` and `sql` schemas look up `$dialog.d` and `$dialog.sql` but write
`$source.*`, so the dialog file must be named after its source (or pass
`-source=<dialog name>`). `sql` also needs `-opt:model=procedure` or
`-opt:model=function`:

    lr -schema=lrschema.sql -opt:model=procedure -source=calc calc

## Python, Go, TypeScript and Rust targets

`lrschema.py`, `lrschema.go`, `lrschema.ts` and `lrschema.rs` generate
modern-language state machines. Like the `pl` and `sql` schemas they want
the dialog file named after its source (or `-source=<dialog name>`):

    lr -schema=lrschema.go -source=calc calc

Each writes your program once (a skeleton, then a stub per new module,
appended when you add modules) and `<dialog>_fsm.<ext>` (tables and the
interpreter, regenerated every time). Modules set events on the dialog:

| Language | Build or run | Set an event |
|----------|--------------|--------------|
| Python | `python3 -c "import calc; calc.main()"` | `lr.the_next_event = lr.ok_event` |
| Go | `go build calc.go calc_fsm.go` | `the_next_event = ok_event` |
| TypeScript | `tsc --strict calc.ts calc_fsm.ts` | `lr.st.the_next_event = lr.ok_event` |
| Rust | `rustc --edition 2021 calc.rs` | `lr.the_next_event = lr::ok_event` |

`tests/py_runtime.py` and `tests/lang_runtime.py` generate a turnstile
dialog and a subdialog-call dialog, build them, run them and check the
output: transitions, the defaults state, exceptions, and that
`Dialog-Return` restores the caller's state.

## Library, limits and packaging

`make -C src lib` builds `liblibero.a`; `libero.h` declares one function,
`lr_run (argc, argv)`, which does what the command line does and returns the
exit status. A fatal error ends the call, not your process. It is not
thread-safe, and memory held by an aborted run is not freed.
`tests/libmode.c` is a working caller.

The dialog size limits (`LR_STATEMAX`, `LR_EVENTMAX`, `LR_MODULEMAX`,
`LR_VECTORMAX`, `LR_SYMBOLMAX`, `LR_FILENAMEMAX`) are 1000 states, events,
modules and vectors by default. Raise them at build time:

    make -C src CPPFLAGS=-DLR_STATEMAX=4000

A dialog that exceeds the default state limit does not fail cleanly yet: it
prints "next state ... is not defined" warnings. A 1500-state chain builds
and lints with the raised limit.

`make install` also installs `lr.1`. Install with Homebrew:

    brew tap nyimbi/tap
    brew install libero

`packaging/homebrew/libero.rb` is the formula (the copy in the
`nyimbi/homebrew-tap` repository is the one Homebrew reads), and
`.github/workflows/release.yml` builds Linux and macOS archives when a
`v*` tag is pushed. v2.33.0 is the first release. `brew audit --strict`
objects that the `lrschema.*` files sit in `bin`; `lr` finds them through
`PATH`, so they stay there for now.

## Checking and exporting a dialog

`-lint` checks a dialog and generates nothing. It warns about states no
event sequence can reach, states with no events, states that cannot reach a
terminating module (a module whose name contains `terminate` or `quit`),
defaults-state handlers that every other state already overrides, and a
`Dialog-Call` without a `Dialog-Return` or the reverse. It exits 3 when it
finds anything:

    lr -lint calc

`-export=json|dot|mermaid|plantuml` writes the flattened machine (superstate
events already inherited) to `<dialog>.json`, `.dot`, `.mmd` or `.puml`, and
also skips code generation. Dashed edges in the DOT output come from the
defaults state. The JSON is the dialog's intermediate representation:
states, events and modules with their table numbers, plus one transition
per defined state and event.

    lr -export=dot calc && dot -Tsvg calc.dot > calc.svg

## Libero Studio

`studio/index.html` is a browser app for drawing, running and stepping
through dialogs. Open it in a browser (it works from `file://`, with no build
step and no network), or serve the folder with `python3 -m http.server`.

To draw, choose `+ State` and click the canvas; choose `+ Transition` and click a
source and a target state (click the same one twice for a loop). Drag
states to move them, wheel to zoom, drag the background to pan. Select a
state or a transition label to rename it, change the next state, edit its
modules, or set superstates. Delete removes the selection.

The dialog text is always shown and follows the canvas. Edit it
and press Apply text to redraw; parse errors are listed by line. Node
positions are kept in a `!studio:` comment line, which `lr` ignores.

Save (Ctrl+S) keeps the dialog in a library in your
browser, asking for a name the first time. Open (Ctrl+O) lists the library
with Open, Rename and Delete, and has an "Open a .l file" button. You can
also drop a `.l` file on the canvas. Export .l downloads a file for use
with `lr`, and Export IR writes the same JSON as `lr -export=json`. The
header shows the name and whether there are unsaved changes, and anything
that would replace unsaved work asks first. The canvas is autosaved, so a
reload or a closed tab brings your work back. The library lives in the
browser's local storage for that address: another browser, another
address, or clearing site data starts empty, so Export .l anything you
cannot lose.

To run a dialog, press Reset: it starts with the `Ok` event (or another one you
pick). Step runs one transition and highlights the state and the edge it
took. Between steps the buttons offer the events the current state
accepts, including those the defaults state handles. Back undoes a step.
A comma separated script of event names is fed in by Step and Run, and Run
stops at termination, at a missing handler, or at a breakpoint (Alt-click
a state or tick the box in its panel). The trace panel shows what
`-animate` prints. `Dialog-Call` and `Dialog-Return` keep a call stack,
shown in the status line.

The Tutorials button opens eight short lessons: meet a
dialog, draw a light switch, events and modules, the Defaults state,
superstates, subdialogs, debugging a run, and generating code with `lr`.
Each step watches what you do on the canvas and says when it is done;
Show me does it for you if you are stuck. Progress is remembered.

The simulator in `studio/core.js` is a third implementation of the
interpreter, next to the generated programs and `tools/lrsim.py`.
`tests/studio_test.js` checks it against `lr -export=json` and `lrsim.py` on
the repository's dialogs. `tests/studio_store_test.js`, `studio_ui_test.js`,
`studio_persist_test.js` and `studio_tutorial_test.js` cover the library, the
page, save and open, and every lesson step (jsdom). Studio does not lint or generate code; use `lr -lint` and `lr` for
that. It runs module names as markers only: modules do nothing, as in the
other simulators.

## Viewing a dialog

`tools/lrview.py` writes one self-contained HTML page for a dialog: a state
diagram (drawn by Graphviz `dot`, each state a link), the dialog listing
with every next state and module linked, and, with `--source`, the program
source with each module banner as a link target.

    python3 tools/lrview.py calc.l --source calc.c -o calc.html

The listings come from Framer, the iMatix companion tool that produced
hypertext versions of dialogs and source in 1997. It is vendored unchanged in
`tools/framer` (Perl, GPLv2 or MPLv2; origin in `sources/INDEX.md`), and still
runs on current Perl. `lrview.py` uses it without its frames, so module links
stay inside one page. A module appears as a link only if the source has a
banner comment for it. Without `dot` the diagram is omitted. You can also run
`framer calc.c calc.l` directly for its three-file frames output.

## Differential testing

`tools/lrsim.py` is an independent interpreter that reads the JSON export.
It prints the `-animate` trace for a scripted run, or with `--coverage`
works out runs that take every reachable transition:

    lr -export=json calc
    python3 tools/lrsim.py calc.json --coverage
    python3 tools/lrsim.py calc.json --trace 0,2 --init 6

`tests/differential.py` uses it as the reference. For each test dialog it
generates C, Python, Go, TypeScript, Rust and Perl programs, feeds each one
the same events through a per-language template in `tests/templates/`,
and diffs every `-animate` trace against the simulator's. Targets and their
build and run commands live in `tests/targets.json`; a target whose
toolchain is missing is skipped. A new language gets the whole harness by
adding a schema, a template and one manifest entry.

    python3 tests/differential.py src/lr [target ...]

The `examples/` directory has two small dialogs and `examples/run.sh`, which
runs the lint, export and Python-trace steps above.

`examples/dialogs/` has eleven dialogs for systems you meet today (circuit
breaker, OAuth device flow, payments, CI jobs, pods and more), all lint clean
and checked across the C, Python and Go generators with
`tests/differential.py --examples`. `examples/apps/` has two complete
programs: a Go circuit-breaker proxy, a Python OAuth device-flow client, a Rust
SMTP server and a Python payments service with webhooks on SQLite, each tested
against real servers or clients and an independent implementation.

## The website

`website/` is the Libero site. Its pages are Markdown in `website/src`, and
`python3 tools/mksite.py` builds them (with the plain-text newsletters in
`website/doc`) into semantic, responsive HTML5 with one stylesheet, a dark
mode and a skip link. Page names are the ones the 1997 site used, so old links
still work. The original hand-written pages are kept in `website/legacy`, and
every newsletter is still available as its original `.txt` next to its HTML
page. The text is the archived 1996 to 1999 iMatix documentation as it was
written, so it describes old versions of Libero. `tests/site_check.py` checks
that every old page still exists, that every link, anchor and image resolves,
and that the committed output matches the sources. The build needs pandoc 3.

## Editor support

`editors/tree-sitter-libero` is a Tree-sitter grammar for `.l` dialogs, with
a highlight query and a test corpus (`tree-sitter generate && tree-sitter
test`). It parses every dialog in this repository without errors.
`editors/vscode` is a VS Code extension that highlights `.l` files with a
TextMate grammar; `node test.js` there checks its scopes (it needs
`vscode-textmate` and `vscode-oniguruma`). I have tested the grammars with
those command-line tools, but not loaded the extension into an editor.

## `pub`

The `pub` directory contains the released artefacts (binaries, source
archives, etc) which are still retrievable; if older releases artefacts
are found they may be added later.  Due to their small size (well under
1MB each), and the fact that development ceased many years ago (so there
will not be growth in the archive), these are added directly into the
git repository.

## `src`

The `src` directory was created from the unpacked contents of
`pub/src/lrsrx232.tgz`, for ease of reference.

The `src/doc` directory was created from the unpacked contents of
`pub/src/lrdoc.zip` and may not exactly match the *rendered*
documentation in the `website` directory.

The code is licensed under the GPL v2, a copy of which can be found in
`src/copying`.

## `website`

The `website` directory contains the *rendered* documentation.  This
is approximately equivalent to the contents of `pub/doc/lrfull.zip`, but
was taken directly from http://legacy.imatix.com/html/libero.

The documentation was built (with `htmlpp`) from a marked up text file.
The latest known version of `htmlpp` source for the documentation is
in `src/doc`, but may not exactly correspond to what is in the `website`
directory.
