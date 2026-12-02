# Example applications

Two complete programs where the dialog drives real work: real HTTP, real
files, a real clock hook. Each directory holds the dialog (`.l`), the program
that fills in the module functions, and tests. `make test` builds the
interpreter with `lr` and runs them; the generated `*_fsm.*` file is not
committed.

## circuit-breaker-go

`cbproxy` reads `GET /path` and `tick` lines on stdin and calls an HTTP
service through a circuit breaker. The dialog is
`../dialogs/circuit-breaker.l`; the Go code makes the calls and counts
failures and ticks. The tests run the whole program against an
`httptest` server and compare it with a plain Go breaker written without the
dialog, on 150 random command sequences. They also check that calls the
breaker rejects never reach the service.

## device-flow-py

`device_flow.py` is the client side of the OAuth device grant (RFC 8628). The
dialog is `../dialogs/oauth-device-flow.l`; the Python code does the HTTP
posts, the polling delay, the slow-down rule and the token file. The tests use
a scripted authorization server on a real socket and compare against a
straight-line client on 120 random scenarios, and check that the token file is
mode 0600 and that Sign-Out removes it. The client does not enforce the
server's `expires_in`; it relies on the server answering `expired_token`.

## What writing them showed

Both apps use the same shape: a module sets `the_next_event` to report what
happened, and `get_external_event` turns outside input into events. Two lessons
from the tests: an event the current state does not accept stops the
interpreter with an error, so the input source must filter what the dialog
cannot take (the device flow does, by reading the generated tables); and the
generated TypeScript interpreter is a synchronous loop, so an asynchronous
`fetch` cannot be called from a module, which is why there is no TypeScript
application here.
