-source=pod_lifecycle

!  A Kubernetes pod, simplified: scheduling, running, crash loops,
!  graceful termination, and a node that drops off the network.

After-Init:
    (--) Ok                  -> Pending

Pending:
    (--) Scheduled           -> Pending
          + Bind-To-Node
    (--) Containers-Ready    -> Running
          + Mark-Ready
    (--) Image-Pull-Failed   -> Pending
          + Back-Off-Pull
    (--) Delete-Requested    -> Terminating
          + Start-Grace-Period

Running:
    (--) Containers-Exited-Zero -> Succeeded
          + Record-Exit
    (--) Container-Crashed   -> Crash-Loop-Back-Off
          + Schedule-Restart
    (--) Node-Lost           -> Unknown
          + Mark-Not-Ready
    (--) Delete-Requested    -> Terminating
          + Send-Term-Signal
          + Start-Grace-Period

Crash-Loop-Back-Off:
    (--) Restart-Timer       -> Running
          + Restart-Container
    (--) Delete-Requested    -> Terminating
          + Start-Grace-Period

Unknown:
    (--) Node-Recovered      -> Running
          + Mark-Ready
    (--) Eviction-Timeout    -> Failed
          + Record-Eviction

Terminating:
    (--) Containers-Stopped  -> Succeeded
          + Record-Exit
    (--) Grace-Period-Elapsed -> Failed
          + Send-Kill-Signal

Succeeded:

Failed:

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
