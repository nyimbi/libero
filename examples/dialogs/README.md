# Example dialogs

Eleven dialogs for state machines you meet in current systems. Each one is
lint clean, every transition is reachable by the reference simulator, and the
C, Python and Go generators produce the same trace for it (`tests/run.sh`).

| File | Models |
|------|--------|
| `circuit-breaker.l` | Closed, open and half-open protection around a failing dependency |
| `retry-backoff.l` | Retries with exponential backoff and a budget |
| `oauth-device-flow.l` | The client side of the OAuth device grant (RFC 8628) |
| `login-mfa.l` | Password, second factor, lock-out |
| `order-lifecycle.l` | Cart to delivery, with cancel and refund |
| `payment-intent.l` | Card payment with 3-D Secure |
| `ci-job.l` | One CI job: queue, run, retry, timeout, cancel |
| `websocket-client.l` | Heartbeats and reconnect with backoff |
| `pod-lifecycle.l` | A Kubernetes pod, including crash loops and a lost node |
| `resumable-upload.l` | Chunked upload that survives a dropped connection |
| `canary-rollout.l` | Staged feature rollout with automatic rollback |

Open any of them in Libero Studio to draw, step and run them, or try
`lr -lint`, `lr -export=mermaid` and `tools/lrview.py` on them.

Some events, such as `Threshold-Reached` or `Gave-Up`, are raised by the
module code of a real program rather than by the outside world. The comment at
the top of each file says which.
