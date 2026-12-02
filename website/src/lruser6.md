---
title: "Using Super-States"
revised: "28 Dec 1996"
author: "Pieter Hintjens"
first: "lruser.htm"
prev: "lruser5.htm"
next: "lruser7.htm"
last: "lruser11.htm"
---

## [Using Super-States]{#TOC7}

Some dialogs have a lot of states that are similar except for small differences, like Expecting-Initial and Expecting-Operand above. We can write these in a more compact way using a shorthand technique called super-states. We put the super-state name between \'\<\' and \'\>\' after the state name:

    Expecting-Initial: <Expecting-Operand>
        (--) End-Mark                   ->
              + Terminate-The-Program

The state inherits the events in the super-state, if they are not already defined. In the above example we say that Expecting-Initial inherits events from Expecting-Operand, and also handles the End-Mark event.

A super-state can itself be based on super-states, to any level. My advice is: use super-states with care to simplify large dialogs. Don\'t exaggerate. Some more points about super-states:

- You can think of super-states as \'local defaults\' states.
- If a super-state is not used anywhere in the dialog, it is not included in the generated code.
- When a state inherits an event, it may change the \'next state\' name. If this is blank, or refers to the super-state (which is semantically the same), it is changed to be the name of the inheriting state.
