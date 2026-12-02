-source=ci_job

!  One job in a CI pipeline: queued, run on a runner, retried if the
!  runner dies, with cancellation and a timeout.

After-Init:
    (--) Ok                  -> Queued

Queued:
    (--) Runner-Assigned     -> Running
          + Start-Steps
    (--) Cancel              -> Cancelled
          + Dequeue-Job

Running:
    (--) Steps-Passed        -> Passed
          + Upload-Artifacts
          + Report-Status
    (--) Steps-Failed        -> Failed
          + Upload-Logs
          + Report-Status
    (--) Runner-Lost         -> Retrying
          + Count-Retry
    (--) Timeout             -> Timed-Out
          + Kill-Runner
          + Report-Status
    (--) Cancel              -> Cancelled
          + Kill-Runner
          + Report-Status

Retrying:
    (--) Retries-Left        -> Queued
          + Requeue-Job
    (--) Retries-Exhausted   -> Failed
          + Report-Status

Passed:

Failed:
    (--) Retry-Requested     -> Queued
          + Requeue-Job

Cancelled:

Timed-Out:
    (--) Retry-Requested     -> Queued
          + Requeue-Job

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
