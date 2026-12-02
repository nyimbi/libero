# Example applications

The dialogs in `../dialogs` show what a state machine looks like. These four
programs show the harder half: what the code around the machine looks like
when it does real work. In each one the dialog decides what may happen next,
and ordinary code in the module functions makes HTTP calls, writes files and
waits on a clock. `make test` in a directory builds the interpreter with `lr`
and runs that app's tests. The generated `*_fsm.*` file is not committed.

| Directory | Language | What it is | Where the dialog lives |
|-----------|----------|-----------|------------------------|
| `circuit-breaker-go` | Go | A circuit breaker in front of an HTTP service | In memory, one per process |
| `device-flow-py` | Python | An OAuth device-grant client | In memory, one per run |
| `smtp-server-rs` | Rust | An inbound SMTP server with Maildir delivery | In memory, one per connection, many at once |
| `payments-py` | Python | A payments API with webhooks, on SQLite | In the database, one row per payment, stored between requests |

The first two are small, so you can read them in one sitting. The last two are
the size of real services and are meant to show how Libero holds up when the
state machine carries a protocol or a business process.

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

## smtp-server-rs

### What mailin is

`mailin` is an inbound SMTP server (RFC 5321). It listens on a port, accepts
mail for the domains you name, and writes each message into a Maildir
(`SPOOL/domain/local/new/`), one copy per recipient, atomically (written in
`tmp/`, synced, then renamed). It speaks HELO and EHLO, MAIL FROM with `SIZE=`
and `BODY=`, RCPT TO, DATA with dot-stuffing, RSET, NOOP, VRFY and QUIT, and
advertises the SIZE, 8BITMIME and ENHANCEDSTATUSCODES extensions. With
`--user name:pass` it also offers AUTH PLAIN, with or without an initial
response, and `--require-auth` refuses MAIL until the client signs in.
Authenticated clients may send to domains the server does not own, and their
messages carry `ESMTPA` in the `Received` header. STARTTLS, EXPN, HELP and the
other optional verbs get `502`.

    mailin --listen 127.0.0.1:2525 --spool ./spool --hostname mx.example.org \
           --domain example.org --max-size 10485760 --max-rcpts 100 \
           [--user NAME:PASS]... [--require-auth] [--idle-secs 300] [--max-conns 1000]

The policy is deliberate. Relaying for strangers is refused (`554 5.7.1`),
mailbox names that could escape the spool (`../x`, `a/b`, a leading dot) are
refused (`553`), `<postmaster>` without a domain is accepted as RFC 5321
section 4.5.1 requires, an idle connection gets `421` and is closed, and a
message over the size limit is read to the end (so the client stays in step),
discarded, and answered `552` without ending the connection.

The dialog is `smtp_server.l`: 48 transitions over eight states (Connected,
Greeted, Awaiting-Credentials, Have-Sender, Have-Recipient, Receiving, and
the start and the defaults state). The code is `smtp_server.rs`, about 560
lines, standard library only.

### Why an SMTP server

SMTP is the standard example of a protocol whose rules are mostly about order:
no MAIL before EHLO, no RCPT before MAIL, no DATA before a recipient, no
nested MAIL, RSET and EHLO clear the transaction. Hand-written servers carry
those rules as scattered boolean checks, and mistakes in them (mail accepted
for the wrong recipient list after an error, a transaction that survives a
reset) are the classic bugs. In the dialog the order is a table you can read
in one screen, draw, lint and simulate in Libero Studio.

It shows the split that makes Libero worth using on a protocol. The dialog
holds the sequencing: which command is legal in which state. The code holds
everything that is not about order: parsing `FROM:<a@b> SIZE=5`, checking
a domain, deciding whether a mailbox name is safe. A `Check-*` module judges
the arguments and then raises an outcome event (`Sender-Accepted`,
`Recipient-Rejected`), so the dialog moves only when the code says the command
was acceptable. A rejected `MAIL` leaves the state where it was without a
line of "if" in the dialog.

It also shows the defaults state doing real work. Twelve events are handled
once, in `Defaults`: NOOP, RSET, VRFY, QUIT, timeouts, disconnects, unknown and
unimplemented verbs, and the "bad sequence" reply for any command used in a
state that does not list it. Without the defaults state those twelve would be
repeated in every state, and all the copies would have to stay in step.

The AUTH exchange shows a state a naive design would hide. After `AUTH PLAIN`
with no initial response the server replies `334` and the next line is
credentials, not a command, even if it says `QUIT`. A dialog state,
Awaiting-Credentials, and a flag in the input source make that explicit, and a
test sends `QUIT` at that point to prove it is read as a password.

### Why Rust

Every other Libero target keeps the dialog state in global variables, which is
fine for one connection but wrong for a server with many. The Rust schema
generates a struct, `Fsm`, that owns the state and a `ctx` field for the
program's own data, so each connection gets its own instance and its own
buffers. `mailin` runs one thread and one `Fsm` per connection with no shared
state except an atomic counter. A server is the case where that matters, and
the Go, Python and C targets could not do it in one process.

### How mailin is tested

The tests (`test_smtp.py`, 23 of them) use only real clients. Python's
`smtplib` is an independent SMTP implementation, so a misreading of the RFC in
the server and in the tests would have to be the same misreading in two
codebases; raw sockets cover what `smtplib` refuses to send.

With `smtplib`: delivery to several recipients with the stored bytes compared
to what was sent, dot-stuffing round trips (leading dots, a lone dot in the
body), an 8-bit body with the null sender, a relay-denied recipient alongside
a good one, all recipients refused, SIZE advertised and enforced, AUTH PLAIN
accepted and refused, and an authenticated relay. With raw sockets: command
sequencing, case-insensitive verbs, syntax errors (`MAIL FROM:nobrackets`,
`<two@@b>`, unknown parameters), over-long command lines, a body over the
limit followed by a new transaction on the same connection, abrupt disconnects
mid-DATA, idle timeouts (also during DATA), the connection and recipient
limits, and mailbox names built to escape the spool.

Two larger checks. Forty threads each send five messages at once: all 200
arrive, none lost, none merged, with unique file names. And a model oracle,
written without the dialog from the RFC, predicts the reply code to each
command in 120 random command streams (EHLO, MAIL, RCPT, DATA, RSET and bad
input in random order); every reply must match.

Break-it checks, all caught: the sender-rejected edge advancing the state, the
bad-sequence reply answering OK, the path-traversal check removed, dot
unstuffing removed, relay check removed, a timeout treated as a disconnect, the
password length check removed, the recipient cap off by one, authentication not
required, and the oversize path not clearing the transaction. That last one
was first missed: the test sent the second message to the same recipient, so a
recipient leaking from the refused message could not be seen. The test now
sends to a different recipient and asserts the first mailbox stayed empty.

### What mailin leaves out

There is no TLS (run it behind a terminator or on a trusted network), no
outbound relaying or queue, no SPF, DKIM or DMARC, no rate limiting or
greylisting, no SMTPUTF8, and no PIPELINING advertised. Delivery to several
recipients is not transactional: a failure on the second leaves the first
copy in place, and a client that retries would deliver the first twice. A real
server would add a queue and a retry policy.

## payments-py

### What it is

A payments API in one Python file (`service.py`, about 475 lines) plus two
small module files, using only the standard library and SQLite. A client
creates a payment intent, attaches a card token, confirms it, handles an
optional 3-D Secure challenge, and can cancel before it is charged or refund
after. The service talks to a payment processor over HTTP to charge, and
sends signed webhooks to a merchant endpoint when things happen.

    POST /v1/intents                      {"amount": 1000, "currency": "usd"}
    GET  /v1/intents/{id}                 state, allowed events, history
    POST /v1/intents/{id}/payment_method  {"token": "tok_..."}
    POST /v1/intents/{id}/confirm
    POST /v1/intents/{id}/challenge       {"passed": true}
    POST /v1/intents/{id}/cancel
    POST /v1/intents/{id}/refunds         {"amount": 400}
    GET  /v1/deliveries?intent={id}       POST /v1/deliveries/{n}/redeliver

Behaviour worth knowing. A request becomes an event; if the dialog does not
accept it in the payment's current state the answer is `409` with the state
and the events that would be accepted, read from the generated tables. Any
POST can carry an `Idempotency-Key`: a repeat with the same body replays the
stored answer (including a stored `409`), and a repeat with a different body
gets `422`. Amounts are integers in minor units. Refunds are capped at what
was captured. Webhooks carry an HMAC-SHA256 signature over the timestamp and
body, retry with exponential backoff, give up after a budget, and can be
redelivered by hand.

There are two dialogs. `payment_intent.l` (six states) is the payment.
`webhook_delivery.l` (four states) is one webhook delivery.

### Why a payments service

A payment is a business process, not a protocol: it lives for minutes or days,
it survives restarts, it talks to systems that fail, and its mistakes cost
money. That is where state machines earn their keep, and also where
hand-written ones go wrong: a payment charged twice after a timeout, a refund
over the captured amount, an event handled in a state that should not accept it.

It demonstrates the pattern the first three apps do not: a dialog instance
stored in a database. A payment is a row holding a state number. To handle a
request the service loads the row, hands the state and one event to the
generated interpreter, and saves the new state. `engine.py` is the only
glue, about 70 lines, and the interpreter is the generated one unchanged: it
starts in the stored state, and when it would ask for another event the
program's `get_external_event` stops it. One request is one run.

It demonstrates the design rule that makes that safe. Modules never do I/O.
They decide and record. The states carry the obligations: Processing means "a
call to the processor is owed", Attempting means "a webhook POST is due", and
Waiting means "due at this time". A worker finds those rows, makes the calls
outside any transaction, and feeds the result back in as an event. So there is
no moment where the money has moved and the database does not say so: if the
process dies after the processor call and before the commit, the row still
says Processing, the restarted worker calls again, and the processor's
idempotency key (the payment id plus a submission number kept in the row)
makes the second call return the first answer. The state change, the history
row and any webhook rows commit in one transaction, so a webhook exists
exactly when the transition it reports happened.

It also shows why the generator's output is a good base: the list of allowed
events in every response, the `409` bodies, and the check that stops a
duplicate confirm all come from the generated action table, not from a second
copy of the rules in the API layer.

### Why plain Python and SQLite

The point is the pattern, not the stack, so the stack is the smallest that is
real: `http.server`, `sqlite3`, `urllib`, no dependencies and nothing to
install. SQLite's `BEGIN IMMEDIATE` gives the serialised writes the design
needs, and swapping in PostgreSQL would change `tx()` and the SQL, not the
dialogs.

### How it is tested

`test_payments.py` has 21 tests over real sockets: the service is the real
HTTP server, and the payment processor and the webhook receiver are real
servers that behave like the real thing, including remembering results by
idempotency key. The worker is driven with a virtual clock, so waits of several
seconds take microseconds and the retry times are asserted exactly.

Covered: the happy path with signature verification, a decline and retry with
another card (a new idempotency key), 3-D Secure passed, failed and timed
out, `409` answers with the allowed list, validation errors that change
nothing, refunds capped at the captured amount, cancel from both early
states, idempotent replays of creates, confirms and refused requests,
processor errors retried with one key and exponential backoff, a processor
that stays down returning the payment to confirmable, webhook retries with
exact delays, giving up, redelivery, a receiver that answers 400 or is not
reachable, and no endpoint configured.

Four checks go beyond examples. Thirty parallel confirms of one payment
produce exactly one `202`, twenty-nine `409`s and one processor request.
Twenty-five parallel payments are each charged exactly once. A **crash test**
starts the real service as a subprocess with a hook that kills it right after
the processor call, checks the money has moved but the database still says
Processing, starts a new process, and checks the payment becomes Succeeded
with the processor asked twice under the same key and charged once, and the
webhook delivered once. And a **model oracle**, written without the dialog,
runs 90 random request streams (attach, confirm, cancel, challenge, refund,
work, time passing) and compares the status code, the state, the allowed
events and the money fields after every step.

The tests found two real bugs during development. The webhook for a payment
that had just succeeded said it was still processing, because modules run
before the state is saved; webhooks are now written after the step from the
final state. And the idempotency record was not stored for refused requests,
because refusals travel as exceptions, so a retry could get a different
answer; refusals are now stored and replayed.

Break-it checks, 13 of 13 caught: a decline returning to confirmable, a
challenge timeout not cancelling, the refund module dropped, cancel without a
webhook (from either early state), a fatal webhook error that keeps retrying,
the refund cap off by one, the same idempotency key for every submission, no
exponential backoff for either retry, the processor attempt budget off by one,
a random idempotency key (a double charge after the crash test), a wrong
signing secret, and refusals not stored for replay. The cancel-from-start case
was first missed and has its own test now.

### What it leaves out

It is one node. The generated interpreter keeps its state in globals, so the
service runs dialog steps one at a time inside a process (a lock; steps do no
I/O, so this is short). Two service processes on one database are safe, since
state guards and idempotency keys stop a double effect, but both would call the
processor for the same payment. There is no authentication on the API, no
rate limiting, no real card handling (tokens are opaque strings and the
processor is a fake), no currency table, and the webhook secret is one static
string. The terminal states (Canceled, Delivered) have no events on purpose, so
`lr -lint` reports "defines no events" for them.

## What the four have in common, and what is missing

All four were written so that a wrong dialog fails a test: each is checked by
a second implementation or a real independent client that does not use the
dialog, on random or concurrent inputs, rather than by a test that repeats the
dialog's own tables. Every one of them found a bug that a hand-picked example
would have missed, and each app's break-it checks were run to see that the
tests notice a deliberate fault.

They also cover the three places a dialog instance can live: in memory for one
run (the breaker and the device flow), in memory per connection with many at
once (mailin), and in a database between requests (payments). Which of those
you need decides the language target and how much glue you write.

There is no TypeScript application. The generated TypeScript `run()` is a
synchronous loop, so a module cannot wait on an asynchronous `fetch`; a real
TypeScript application would need the interpreter turned into an async loop
first. Nine of the eleven dialogs in `../dialogs` have no application, and
`../dialogs/README.md` says what each one models.
