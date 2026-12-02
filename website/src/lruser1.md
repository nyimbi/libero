---
title: "The Dialog File Syntax"
revised: "28 Dec 1996"
author: "Pieter Hintjens"
first: "lruser.htm"
prev: "lruser.htm"
next: "lruser2.htm"
last: "lruser11.htm"
---

## [The Dialog File Syntax]{#TOC2}

This is the skeleton.l file - it is a useful starting point for new dialogs:

    !
    !   myprogd.l   Dialog description for myprog.c
    !
    !   Written:    yy/mm/dd  My name
    !   Revised:    yy/mm/dd
    !
    !   Syntax:  '!' comment header
    !            -option[=value]
    !            [ state-name ':' [ '<'Superstate-Name'>' ]...
    !                  [ '(' event-nbr ')' event-name [ '->' next-
    state ]
    !                  [ '+' module-name ]... ]... ]...
    !
    -source=myprog

    After-Init:
        (--) Ok                         ->
              +
        (--) Error                      ->
              + Terminate-The-Program

    Defaults:
        (--) Exception                  ->
              + Terminate-The-Program

The dialog file defines a series of *states*: the first state in the dialog is the starting state, and the remaining states can come in any order. You cannot define the same state twice. A state carries a name, which is purely for your (the reader\'s) information. A state allows one or more *events*. The ordering of events within a state is not important. Each event looks like this:

        (--) Event-Name                 -> Next-State-Name
              + Module-To-Execute
              + Module-To-Execute
              ...

The module list is executed when that event occurs in the state. The module list can be empty. The next state name can be blank, meaning \'the current state\'. Otherwise the next state name refers to another state within the dialog, excluding the initial starting state.

The module names correspond to functions, blocks, procedures, etc. in the program. Since various languages and individuals like different conventions for naming modules, Libero always uses Names-Like-This, which may refer to pieces of code labelled \'NamesLikeThis\', \'names_like_this\', \'NAMES-LIKE- THIS\', etc.

The program always refers to events by adding the suffix \'-Event\'. Thus, if a dialog refers to an event \'Ok\', the program will refer to \'Ok-Event\', allowing for whatever name-mashing the language imposes.

A program never refers to state/next-state names. These are there only to make the dialog more readable, and useful. You could, if you wanted to, refer to states as \'S1\', \'S2\', \'S3\', instead of \'Expecting-Token\', \'Have- Number\', \'Have-String\'. Hahaha. I\'ve seen people doing this.

An event name \'\$other\' is taken to mean \'all other events\'. This is shorthand for typing all other events in the dialog: any event you did not already handle in the state gets the \'\$other\' handling.

Note that:

- You can put a comment anywhere, starting with \'!\' until the end of the line. I advise you to put comments on lines of their own; the pretty printing function in Libero will then work better.
- You can put options before the first state, several per line or one per line. If you put several on one line, separate them by spaces as you do on the command line.
- You need one or more spaces between words. Libero is not fussy about the amount of blank space or line breaks between words. However, I recommend the layout above as it is easy to read, and if you use Libero for Windows, it will rewrite the dialog in this format in any case.
- Use an editor that lets you cut and paste lines easily, and that works in overwrite mode. This is the easiest way to write dialogs.
- If you intend to move dialog files between systems (MS-DOS, UNIX, VMS,\...) don\'t use tabs. These don\'t align the same on different systems.
- It is quite okay to make a sloppy dialog; the -pretty option in Libero will straighten things out. However, a good programmer should need this.
