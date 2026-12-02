# Example applications

The dialogs in `../dialogs` show what a state machine looks like. These two
programs show the harder half: what the code around the machine looks like
when it does real work. In each one the dialog decides what may happen next,
and ordinary code in the module functions makes HTTP calls, writes files and
waits on a clock. `make test` in a directory builds the interpreter with `lr`
and runs that app's tests. The generated `*_fsm.*` file is not committed.

## How an application is put together

Every Libero program has the same shape, whatever the language.

1. The interpreter (the generated `*_fsm` file) holds the dialog as tables and
   loops: look up the transition for the current state and event, run its
   modules, move to the next state.
2. Each module is a plain function you write. It does the work, and it tells
   the interpreter what happened by setting `the_next_event`.
3. `get_external_event` is where the outside world enters. When no module has
   raised an event, the interpreter calls it, and it must set one.

The design rule that follows is to keep decisions in the dialog and effects in
the modules. A module reports ("the call failed") and never chooses
("so open the breaker"). The dialog chooses.

## circuit-breaker-go

### What cbproxy is

`cbproxy` stands between a client and an HTTP service. It reads one command
per line on stdin, `GET /path` or `tick`, and prints one line per outcome:
`ok /path`, `fail /path`, `rejected /path`, and `breaker opened`,
`breaker half-open` or `breaker closed` when the state changes. After 3
consecutive failures (`CB_THRESHOLD`) it stops calling the service and answers
`rejected`. After 2 ticks (`CB_COOLDOWN`) it lets one probe call through. If
the probe succeeds the breaker closes; if it fails the breaker opens again.
`CB_BASE` sets the service address. A response with a status below 300 counts
as success; anything else, including a refused connection or a timeout,
counts as a failure.

The dialog is `circuit_breaker.l`, a copy of `../dialogs/circuit-breaker.l`.
The Go code is `circuit_breaker.go`: `call` makes the request, and the module
functions count failures and ticks.

### Why a circuit breaker

The circuit breaker is the best-known example of a pattern that people get
subtly wrong in ad hoc code. The classic mistakes are all state mistakes:
counting failures while open, forgetting to reset the count on success,
letting several probes through at once, or never leaving half-open. A state
machine states those rules in one place where they can be read, drawn and
tested, which is the case Libero was built for.

It also exercises three features that a first example should show. Modules
raise events themselves (`Count-Failure` raises `Threshold-Reached`;
`Check-Cool-Down` raises `Cool-Down-Elapsed`), so the dialog reacts to
conditions that only code can compute. The defaults state absorbs `Tick` in
states that do not care about time, so the dialog has no repeated no-op
lines. And one event, `Call-Requested`, means three different things in three
states (admit, reject, probe), which is the point of dispatching on state.

### Why Go

The interpreter Libero generates for Go is a plain loop over global state,
which fits a small command-line tool. Go's standard library also supplies
what the test needs: `net/http/httptest` gives a real server on a real socket
without any mocking.

### How cbproxy is tested

The tests run the whole program, interpreter and module code together, against
an `httptest` server. A path ending in `/ok` succeeds and any other path
fails with 503.

An oracle is a second implementation written from the written description of a
circuit breaker with no use of the dialog. The test feeds both the same 150
random command sequences, with random thresholds (1 to 4) and cool-downs (1
to 3), skewed toward failures and ticks so every state is reached. The output
lines must match exactly, and the number of requests the server saw must
equal the number the oracle says were admitted. That last check is what proves
that a rejected call never leaves the process. Three fixed tests add the
full open-recover-close story, the failed probe, and a service that is not
listening at all.

Break-it checks, all caught by the tests: `>=` changed to `>` on the failure
threshold, the same on the cool-down, 5xx counted as success, the half-open
failure edge changed to stay closed, and the open state admitting calls.

### What cbproxy leaves out

Time is a `tick` command, not a clock, so the cool-down is counted in ticks.
A real deployment would turn a timer into ticks in `get_external_event`. There
is one breaker per process, not one per downstream service.

## device-flow-py

### What the client is

`device_flow.py` is the client side of the OAuth 2.0 device authorization
grant (RFC 8628), the flow used by a TV or a command-line tool that cannot show
a browser. It asks the server for a device code, prints the code the user must
enter at a web address, then polls the token endpoint at the interval the
server set. It waits 5 seconds longer after every `slow_down` answer, as the
RFC requires. On success it writes the tokens to a file with mode 0600. It
reports a denied or expired request, and it reports a server that fails or
answers nonsense.

    device_flow.py [--base URL] [--client-id ID] [--tokens FILE] [EVENT ...]

Extra arguments are things the user does, in order: `Cancel` while waiting,
`Sign-Out` once signed in. An event the current state cannot take is skipped
with a note on stderr instead of stopping the program.

The dialog is `device_flow.l`, a copy of `../dialogs/oauth-device-flow.l`
with its `-source` option changed to match the file name. The Python code
posts the forms, sleeps, and stores or removes the token file.

### Why device flow

Device flow is a protocol, and protocols are state machines with a hostile
counterpart: the server may answer pending, slow down, denied, expired, an
HTTP error, or garbage, and the client has to behave correctly for each. The
RFC states the polling rules in prose; the dialog turns them into a table
that can be checked against the text, and the flow has several distinct ways
to end (signed in, denied, expired, error, cancelled), which makes it a
good test of a dialog's coverage.

It shows two things the circuit breaker does not. First, the timer is an
input: while the dialog waits for the user it also waits for the poll
interval, so `get_external_event` has two sources and must decide between
them (a pending `Cancel` wins over the timer). Second, the dialog has a
retry loop that changes behaviour with history, because the interval grows
with each `slow_down`. The dialog does not hold the interval; the module
does. That split between control state (in the dialog) and data (in the
program) is the main design decision a Libero author has to make, and this
app shows where it falls.

### Why Python

The standard library is enough: `urllib` for the client and `http.server` for
the test server, so the example has no dependencies and runs anywhere Python
does. The Python target also has the tables exposed (`LR_action`), which the
app uses to ask whether a state accepts an event.

### How the client is tested

The server is a real `http.server` on a real socket with a scripted list of
poll answers. The clock is a recording `sleep`, so a flow that would wait
several seconds takes milliseconds and can assert the exact sequence of waits.

Fixed tests cover the happy path with pending and slow-down answers (waits of
3, 3, 8, 8 seconds), denied, expired, HTTP 500 and garbage from the token
endpoint, a failing or incomplete device endpoint, cancel before the first
poll (no token request is made), sign-out removing the file, an unreachable
server, and the file mode.

The oracle here is a straight-line `while` loop that follows the RFC steps,
using a different HTTP helper. It runs 120 random scenarios, each with a random
device endpoint, random poll answers ending in a terminal one, a random
interval, and a random user event. The output, the list of sleeps, the stored
tokens and the exact requests the server received must all match.

The random runs found a real bug before the apps were finished: a user event
the state could not take (Sign-Out before signing in) crashed the interpreter.
The input source now checks the tables first.

Break-it checks, all caught: the slow-down increase changed from 5 to 1, file
mode 0644, the cancel check removed, pending mapped to slow-down, the dialog's
slow-down edge losing its interval increase, and the denied edge reporting
"expired".

### What the client leaves out

The client ignores the server's `expires_in`, so it relies on the server
answering `expired_token`. It does not refresh tokens, and it keeps one
session at a time.

## What the two have in common, and what is missing

Both programs were written so that a wrong dialog fails a test: each is checked
by a second implementation that does not use the dialog, on random inputs,
rather than by a test that repeats the dialog's own tables. Both found a bug
that a hand-picked example would have missed.

There is no TypeScript or Rust application. The generated TypeScript `run()` is
a synchronous loop, so a module cannot wait on an asynchronous `fetch`; a
real TypeScript application would need the interpreter turned into an async
loop first. The other nine dialogs in `../dialogs` have no application, and
`../dialogs/README.md` says what each one models.
