---
title: "Syntax Of Logical Conditions"
revised: "15 Apr 1996, 18:33 12 Apr 1996"
author: "Pieter Hintjens"
first: "lrtech.htm"
prev: "lrtech3.htm"
next: "lrtech5.htm"
last: "lrtech13.htm"
---

## [Syntax Of Logical Conditions]{#TOC7}

The `:if` and `:do while` commands output some code depending on a logical-condition. Some examples:

    :if $debug
    :  echo "version is $version"
    :endif
    :do while $counter > 0
       ...
    :enddo

A logical condition has two possible forms:

    :if [not] [test] expr1 [logical_operator expr2]
    :while [not] [test] expr1 [logical_operator expr2]

    :if [not] [standard_test]
    :while [not] [standard_test]

### [Logical Operators]{#TOC8}

You can make a condition by comparing two expressions. The \'test\' keyword is optional and I normally don\'t use it. The expressions can be numeric or string; if either is a string, Libero treats both as strings. The logical operator can be one of:

These are the logical operators:

- `=` - *expr1* is equal to *expr2*. `==` is also okay.
- `<>` - *expr1* is not equal to *expr2*. `!=` is also okay.
- `<` - *expr1* is less than *expr2*.
- `<=` - *expr1* is less than or equal to *expr2*.
- `>` - *expr1* is greater than *expr2*.
- `>=` - *expr1* is greater than or equal to *expr2*.

### [Standard Tests]{#TOC9}

Libero provides these standard tests:

exist *filename*
: *filename* exists in the current directory.

animate
: The dialog uses the -animation option.

check
: The dialog uses the -check option.

caps
: The dialog uses the -style=caps option.

cobol
: The dialog uses the -style=cobol option.

headline
: The dialog uses the -style=headline option.

normal
: The dialog uses the -style=normal option.

plain
: The dialog uses the -style=plain option.

title
: The dialog uses the -style=title option.

defaults
: The dialog defines a Defaults state.

state *name*
: *name* is a state in the dialog.

event *name*
: *name* is an event in the dialog.

module *name*
: *name* is a module in the dialog.
