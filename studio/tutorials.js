/*  Libero Studio tutorials.
 *
 *  A lesson is {id, title, summary, start, steps}.  `start` is the dialog
 *  loaded when the lesson begins.  A step is
 *    {title, text: [paragraphs], code?: string,
 *     check?: (c) => bool,   // true when the learner has done what the step asks
 *     solve?: (api) => void} // does it for them ("Show me"); tests use it too
 *  A step without `check` is reading: Next is always enabled.
 *
 *  `c` (check context): model, sim, machine, breakpoints, and helpers
 *    c.st(name)            the model state, or undefined
 *    c.ev(state, event)    the model event, or undefined
 *    c.here()              name of the current state of the running dialog
 *    c.count(text)         how many times `text` appears in the trace
 *    c.backs()             how many times Back was pressed this run
 *  `api` (see app.js): addState, addTransition, setNext, setModules, setSupers,
 *    reset, step, send, back, setScript, run, toggleBreakpoint.             */
(function (root) {
  'use strict';

  const TURNSTILE = `-source=turnstile

After-Init:
    (--) Ok                  -> Locked
          + Get-Next-Input

Locked:
    (--) Coin                -> Unlocked
          + Count-Coin
    (--) Push                -> Locked
          + Count-Violation

Unlocked:
    (--) Coin                -> Unlocked
          + Count-Coin
    (--) Push                -> Locked

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
`;

  const SUBCALL = `-source=subcall

After-Init:
    (--) Ok                  -> Outer
          + Note-Start

Outer:
    (--) Go                  -> Inner
          + Dialog-Call
          + Note-Enter
    (--) Return              -> Outer
          + Note-Back
    (--) Quit                ->
          + Terminate-The-Program

Inner:
    (--) Done                -> Inner
          + Note-Leave
          + Dialog-Return
`;

  const LESSONS = [
    {
      id: 'meet',
      title: '1. Meet a dialog',
      summary: 'Read a small state machine and run it.',
      start: TURNSTILE,
      steps: [
        {
          title: 'States and transitions',
          text: [
            'A Libero dialog describes a state machine. Each box on the canvas is a state, and each arrow is a transition that happens when an event arrives.',
            'This turnstile starts in After-Init (double border, arrow pointing in). It is locked until someone puts in a coin.',
          ],
        },
        {
          title: 'Take the first step',
          text: ['Press Step in the Run panel. A generated program always starts by handling an Ok event, so the machine moves from After-Init to Locked.'],
          check: (c) => c.here() === 'Locked',
          solve: (a) => { a.reset(); a.step(); },
        },
        {
          title: 'Send some events',
          text: ['Now the machine waits for input. Click Coin, then Push. Watch the highlighted state and the orange edge, and read the trace underneath.'],
          check: (c) => c.count('Coin-Event') >= 1 && c.count('Push-Event') >= 1,
          solve: (a) => { a.send('Coin'); a.send('Push'); },
        },
        {
          title: 'Undo with Back',
          text: ['Every step can be undone. Press Back twice and the machine returns to where it was.'],
          check: (c) => c.backs() >= 2,
          solve: (a) => { a.back(); a.back(); },
        },
        {
          title: 'Read the source',
          text: [
            'The Dialog source panel shows the same machine as text. A name ending in a colon starts a state. Each (--) line is an event, and the name after -> is the next state. Lines starting with + are modules: the pieces of your program that run when the event happens, in the order listed.',
            'An empty next state, as on Defaults, means stay where you are.',
          ],
        },
      ],
    },

    {
      id: 'draw',
      title: '2. Draw a light switch',
      summary: 'Build a dialog from scratch with the drawing tools.',
      start: '-source=light\n\nAfter-Init:\n',
      steps: [
        {
          title: 'Add a state',
          text: ['Choose + State, then click an empty spot on the canvas. Select the new state and rename it Off in the Selection panel.'],
          check: (c) => !!c.st('Off'),
          solve: (a) => a.addState('Off'),
        },
        {
          title: 'Add a second state',
          text: ['Do the same again and call this one On.'],
          check: (c) => !!c.st('On'),
          solve: (a) => a.addState('On'),
        },
        {
          title: 'Start the machine',
          text: ['Choose + Transition, click After-Init, then click Off. Select the new arrow and rename its event Ok. Every dialog needs this first transition: it is how the machine gets going.'],
          check: (c) => { const e = c.ev('After-Init', 'Ok'); return !!e && e.next === 'Off'; },
          solve: (a) => a.addTransition('After-Init', 'Off', 'Ok'),
        },
        {
          title: 'Flip the switch both ways',
          text: ['Add a transition from Off to On and another from On to Off, and name both events Press.'],
          check: (c) => { const a = c.ev('Off', 'Press'), b = c.ev('On', 'Press'); return !!a && !!b && a.next === 'On' && b.next === 'Off'; },
          solve: (a) => { a.addTransition('Off', 'On', 'Press'); a.addTransition('On', 'Off', 'Press'); },
        },
        {
          title: 'Attach a module',
          text: ['Select the Press arrow from Off to On and type Light-On in the modules box. When you generate code, Libero will call a function with that name whenever this transition runs.'],
          check: (c) => { const e = c.ev('Off', 'Press'); return !!e && e.modules.length >= 1; },
          solve: (a) => a.setModules('Off', 'Press', ['Light-On']),
        },
        {
          title: 'Run it',
          text: ['Press Reset, then Step to take the Ok transition, then send Press twice. The light should end up Off again.'],
          check: (c) => c.count('Press-Event') >= 2 && c.here() === 'Off',
          solve: (a) => { a.reset(); a.step(); a.send('Press'); a.send('Press'); },
        },
      ],
    },

    {
      id: 'parts',
      title: '3. Events, modules and next states',
      summary: 'What each part of a transition does.',
      start: `-source=door

After-Init:
    (--) Ok                  -> Closed

Closed:
    (--) Open                -> Opened
          + Squeak

Opened:
    (--) Close               -> Closed
`,
      steps: [
        {
          title: 'The three parts',
          text: [
            'Every transition has an event (what happened), a next state (where to go) and a list of modules (what to do).',
            'Libero runs the modules from top to bottom, then enters the next state.',
          ],
        },
        {
          title: 'Add a second module',
          text: ['Select the Open arrow from Closed to Opened. Below Squeak, add a second module called Log-Open on its own line.'],
          check: (c) => { const e = c.ev('Closed', 'Open'); return !!e && e.modules.join() === 'Squeak,Log-Open'; },
          solve: (a) => a.setModules('Closed', 'Open', ['Squeak', 'Log-Open']),
        },
        {
          title: 'Stay in a state',
          text: ['Select the Close arrow and set its next state to (stay in this state). In the source text this becomes an empty target after ->.'],
          check: (c) => { const e = c.ev('Opened', 'Close'); return !!e && e.next === ''; },
          solve: (a) => a.setNext('Opened', 'Close', ''),
        },
        {
          title: 'See the difference',
          text: ['Press Reset and Step, send Open, then send Close. The door stays Opened, because Close no longer leaves the state.'],
          check: (c) => c.count('Close-Event') >= 1 && c.here() === 'Opened',
          solve: (a) => { a.reset(); a.step(); a.send('Open'); a.send('Close'); },
        },
      ],
    },

    {
      id: 'defaults',
      title: '4. The Defaults state',
      summary: 'Handle an event once for every state.',
      start: `-source=player

After-Init:
    (--) Ok                  -> Stopped

Stopped:
    (--) Play                -> Playing
          + Start-Audio

Playing:
    (--) Stop                -> Stopped
          + Stop-Audio
`,
      steps: [
        {
          title: 'A fallback for every state',
          text: [
            'A state named Defaults is special. When the current state has no transition for an event, Libero looks in Defaults. It is the place for things like Quit or Error that should work everywhere.',
          ],
        },
        {
          title: 'Add Defaults',
          text: ['Add a state called Defaults. Give it a Quit transition that stays in the same state and has one module, Terminate-The-Program. Libero knows that module name: it ends the run.'],
          check: (c) => { const e = c.ev('Defaults', 'Quit'); return !!e && e.next === '' && e.modules.join() === 'Terminate-The-Program'; },
          solve: (a) => { a.addState('Defaults'); a.addTransition('Defaults', '', 'Quit', ['Terminate-The-Program']); },
        },
        {
          title: 'Quit from anywhere',
          text: ['Reset, Step, send Play, then send Quit. Neither Stopped nor Playing mentions Quit, yet it works in both. The dashed state on the canvas is Defaults.'],
          check: (c) => !!c.sim && c.sim.done && c.count('Play-Event') >= 1,
          solve: (a) => { a.reset(); a.step(); a.send('Play'); a.send('Quit'); },
        },
      ],
    },

    {
      id: 'super',
      title: '5. Superstates',
      summary: 'Share events between states by inheritance.',
      start: `-source=editor

After-Init:
    (--) Ok                  -> Idle

Idle:
    (--) Key                 -> Typing

Typing:
    (--) Key                 -> Typing

Common:
    (--) Help                ->
          + Show-Help
`,
      steps: [
        {
          title: 'Inherit events',
          text: [
            'A state can inherit the events of another, its superstate. Here Common holds a Help event that Idle and Typing should both handle, without writing it twice.',
            'An event the state defines itself always wins over an inherited one.',
          ],
        },
        {
          title: 'Point two states at Common',
          text: ['Select Idle and type Common in the Inherits box. Then do the same for Typing. A dotted line connects a state to its superstate.'],
          check: (c) => ['Idle', 'Typing'].every((n) => c.st(n) && c.st(n).supers.some((s) => s.toLowerCase() === 'common')),
          solve: (a) => { a.setSupers('Idle', ['Common']); a.setSupers('Typing', ['Common']); },
        },
        {
          title: 'Use it in both states',
          text: ['Reset and Step. Send Help in Idle, send Key to reach Typing, then send Help there too. Both work, but only Common defines Help.'],
          check: (c) => c.count('Help-Event') >= 2 && c.count('Key-Event') >= 1,
          solve: (a) => { a.reset(); a.step(); a.send('Help'); a.send('Key'); a.send('Help'); },
        },
        {
          title: 'Look at the generated source',
          text: ['In the source panel, the lines <Common> under Idle and Typing are the inheritance. When Libero reads this file it copies the missing events into each state, so the generated tables contain a full set of transitions.'],
        },
      ],
    },

    {
      id: 'subdialog',
      title: '6. Subdialogs: call and return',
      summary: 'Dialog-Call and Dialog-Return keep a stack.',
      start: SUBCALL,
      steps: [
        {
          title: 'A dialog inside a dialog',
          text: [
            'Libero has two built-in modules. Dialog-Call remembers the current state and moves on. Dialog-Return goes back to that remembered state and raises a Return event there.',
            'Here Outer calls into Inner on Go, and Inner returns on Done.',
          ],
        },
        {
          title: 'Make the call',
          text: ['Reset and Step, then send Go. The status line shows the call stack: Outer is waiting.'],
          check: (c) => !!c.sim && c.sim.cfg.stack.length === 1 && c.here() === 'Inner',
          solve: (a) => { a.reset(); a.step(); a.send('Go'); },
        },
        {
          title: 'Return',
          text: ['Send Done. The machine pops the stack and is back in Outer, with a Return event raised for it to handle. Find (=>) Return-Event in the trace. The status line says the next event is Return.'],
          check: (c) => !!c.sim && c.sim.cfg.stack.length === 0 && c.here() === 'Outer' && c.count('Return-Event') >= 1,
          solve: (a) => a.send('Done'),
        },
        {
          title: 'Handle Return and finish',
          text: ['Press Step to let Outer handle the Return event (it runs Note-Back). Then send Quit to end the run.'],
          check: (c) => !!c.sim && c.sim.done && c.count('Note-Back') >= 1,
          solve: (a) => { a.step(); a.send('Quit'); },
        },
      ],
    },

    {
      id: 'debug',
      title: '7. Debugging a run',
      summary: 'Breakpoints, scripts and stepping back.',
      start: TURNSTILE,
      steps: [
        {
          title: 'Set a breakpoint',
          text: ['Alt-click the Unlocked state (or select it and tick Breakpoint). A red dot appears. Run will stop whenever the machine arrives there.'],
          check: (c) => c.breakpoints.has('unlocked'),
          solve: (a) => a.toggleBreakpoint('Unlocked'),
        },
        {
          title: 'Run a script',
          text: ['Type Push, Coin, Push, Coin, Quit in the Script box. Press Reset, then Run. It feeds the events one by one and stops at the breakpoint.'],
          check: (c) => !!c.sim && !c.sim.done && c.here() === 'Unlocked' && c.sim.history.length >= 3,
          solve: (a) => { a.setScript('Push, Coin, Push, Coin, Quit'); a.reset(); a.run(); },
        },
        {
          title: 'Run to the end',
          text: ['Press Run again until the script finishes and the dialog terminates. Each press continues from where it stopped.'],
          check: (c) => !!c.sim && c.sim.done,
          solve: (a) => { a.run(); a.run(); },
        },
        {
          title: 'Go back and look',
          text: ['Press Back a few times to walk the run backwards and watch the highlight move. A mistake in a dialog is much easier to see this way than in generated code.'],
          check: (c) => c.backs() >= 3,
          solve: (a) => { a.back(); a.back(); a.back(); },
        },
      ],
    },

    {
      id: 'code',
      title: '8. From dialog to code',
      summary: 'Save the dialog and generate a program with lr.',
      start: TURNSTILE,
      steps: [
        {
          title: 'Keep your work',
          text: [
            'Use Save to keep a dialog in this browser, and Export .l to download a file for use with lr. Your canvas is also restored automatically if you reload the page.',
            'Libero Studio runs modules as markers only. Generating code is what makes them real.',
          ],
        },
        {
          title: 'Check the dialog',
          text: ['After exporting turnstile.l, ask lr to look for mistakes such as unreachable states or states that can never terminate. It generates nothing and exits with 3 if it finds something.'],
          code: 'lr -lint turnstile',
        },
        {
          title: 'Generate a program',
          text: ['Pick a schema for your language. This writes turnstile.py (a skeleton with a stub for each module) and turnstile_fsm.py (the tables and the interpreter). The -animate option makes the generated program print the same trace you see here.'],
          code: 'lr -schema=lrschema.py -animate -source=turnstile turnstile\n'
            + '# other schemas: lrschema.c  .go  .ts  .rs  .pl  .sql',
        },
        {
          title: 'Draw it elsewhere',
          text: ['lr can also write the machine for other tools. The JSON is what Studio exports too.'],
          code: 'lr -export=mermaid turnstile   # also json, dot, plantuml\n'
            + 'python3 tools/lrview.py turnstile.l --source turnstile.py -o turnstile.html',
        },
      ],
    },
  ];

  const api = { LESSONS };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.LiberoTutorials = api;
})(typeof self !== 'undefined' ? self : this);
