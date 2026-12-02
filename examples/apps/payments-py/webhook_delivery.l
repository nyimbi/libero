-source=webhook_delivery

!  One webhook delivery, stored between attempts.  Attempting means an HTTP
!  POST is due now; Waiting means it is due at next_at.  The service's worker
!  does the POST and feeds the result back as an event.

After-Init:
    (--) Ok                      -> Attempting

Attempting:
    (--) Response-Ok             -> Delivered
          + Record-Success
    (--) Retryable-Error         -> Waiting
          + Schedule-Retry
    (--) Fatal-Error             -> Failed
          + Record-Failure

Waiting:
    (--) Timer-Fired             -> Attempting
    (--) Gave-Up                 -> Failed
          + Record-Failure

Delivered:

Failed:
    (--) Redeliver               -> Attempting
          + Reset-Attempts
