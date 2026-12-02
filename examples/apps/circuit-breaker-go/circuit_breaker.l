-source=circuit_breaker

!  Circuit breaker (Nygard, "Release It!"): stop calling a failing
!  dependency, wait, then probe it before trusting it again.
!  Events come from the caller and a clock; Count-Failure raises
!  Threshold-Reached when too many failures have piled up.

After-Init:
    (--) Ok                  -> Closed

Closed:
    (--) Call-Requested      -> Closed
          + Admit-Call
    (--) Call-Succeeded      -> Closed
          + Reset-Failures
    (--) Call-Failed         -> Closed
          + Count-Failure
    (--) Threshold-Reached   -> Open
          + Start-Cool-Down
          + Notify-Opened

Open:
    (--) Call-Requested      -> Open
          + Reject-Call
    (--) Tick                -> Open
          + Check-Cool-Down
    (--) Cool-Down-Elapsed   -> Half-Open
          + Notify-Half-Open

Half-Open:
    (--) Call-Requested      -> Half-Open
          + Admit-Probe
    (--) Call-Succeeded      -> Closed
          + Reset-Failures
          + Notify-Closed
    (--) Call-Failed         -> Open
          + Start-Cool-Down
          + Notify-Opened

Defaults:
    (--) Tick                ->
    (--) Quit                ->
          + Terminate-The-Program
