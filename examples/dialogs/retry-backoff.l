-source=retry_backoff

!  A request with exponential backoff and jitter.  Schedule-Retry raises
!  Gave-Up when the attempt budget is spent.

After-Init:
    (--) Ok                  -> Idle

Idle:
    (--) Start               -> Attempting
          + Reset-Attempts
          + Send-Request

Attempting:
    (--) Response-Ok         -> Succeeded
          + Report-Success
    (--) Retryable-Error     -> Waiting
          + Schedule-Retry
    (--) Timeout             -> Waiting
          + Schedule-Retry
    (--) Fatal-Error         -> Failed
          + Report-Failure

Waiting:
    (--) Timer-Fired         -> Attempting
          + Send-Request
    (--) Gave-Up             -> Failed
          + Report-Failure
    (--) Cancel              -> Idle
          + Cancel-Timer

Succeeded:
    (--) Reset               -> Idle

Failed:
    (--) Reset               -> Idle

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
