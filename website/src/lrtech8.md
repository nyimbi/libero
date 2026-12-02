---
title: "General Rules for Code Generation"
revised: "15 Apr 1996, 18:33 12 Apr 1996"
author: "Pieter Hintjens"
first: "lrtech.htm"
prev: "lrtech7.htm"
next: "lrtech9.htm"
last: "lrtech13.htm"
---

## [General Rules for Code Generation]{#TOC23}

- A string may be delimited by a single or double quote character.
- Inside a string, the sequence \'\\n\' is treated as a newline character. The sequence \'\\t\' is treated as a tab character. Any other character prefixed by \'\\\' is treated as itself.
- Libero issues a warning message if a non-blank line has to be discarded because there is no output open.
- If you have trouble generating what you want, use the -trace option: this shows each schema line, before and after any variable expansion.
