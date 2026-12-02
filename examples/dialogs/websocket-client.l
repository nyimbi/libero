-source=websocket_client

!  A WebSocket-style client that keeps its connection alive: heartbeats,
!  reconnects with backoff, and closes cleanly on request.

After-Init:
    (--) Ok                  -> Disconnected

Disconnected:
    (--) Connect-Requested   -> Connecting
          + Open-Socket

Connecting:
    (--) Socket-Opened       -> Open
          + Reset-Backoff
          + Start-Heartbeat
    (--) Socket-Failed       -> Backing-Off
          + Schedule-Reconnect
    (--) Close-Requested     -> Disconnected
          + Abort-Socket

Open:
    (--) Message-Received    -> Open
          + Deliver-Message
    (--) Send-Requested      -> Open
          + Write-Message
    (--) Heartbeat-Due       -> Open
          + Send-Ping
    (--) Pong-Received       -> Open
          + Clear-Pong-Timer
    (--) Pong-Timeout        -> Backing-Off
          + Abort-Socket
          + Schedule-Reconnect
    (--) Socket-Closed       -> Backing-Off
          + Schedule-Reconnect
    (--) Close-Requested     -> Closing
          + Send-Close-Frame

Closing:
    (--) Socket-Closed       -> Disconnected
          + Stop-Heartbeat
    (--) Pong-Timeout        -> Disconnected
          + Abort-Socket

Backing-Off:
    (--) Backoff-Elapsed     -> Connecting
          + Open-Socket
    (--) Close-Requested     -> Disconnected
          + Cancel-Reconnect

Defaults:
    (--) Heartbeat-Due       ->
    (--) Quit                ->
          + Terminate-The-Program
