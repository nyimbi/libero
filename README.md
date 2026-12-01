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
    make test                 # 27 golden-file cases, see tests/run.sh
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
