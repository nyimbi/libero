-source=oauth_device_flow

!  OAuth 2.0 device authorization grant (RFC 8628), the client side: ask
!  for a code, show it, poll the token endpoint at the server's pace.

After-Init:
    (--) Ok                  -> Idle

Idle:
    (--) Start               -> Requesting-Code
          + Request-Device-Code

Requesting-Code:
    (--) Code-Received       -> Waiting-For-User
          + Show-User-Code
          + Start-Poll-Timer
    (--) Request-Failed      -> Failed
          + Report-Error

Waiting-For-User:
    (--) Poll-Timer          -> Polling
          + Poll-Token-Endpoint
    (--) Cancel              -> Idle
          + Stop-Poll-Timer

Polling:
    (--) Authorization-Pending -> Waiting-For-User
          + Start-Poll-Timer
    (--) Slow-Down           -> Waiting-For-User
          + Increase-Poll-Interval
          + Start-Poll-Timer
    (--) Access-Granted      -> Authorized
          + Store-Tokens
    (--) Access-Denied       -> Failed
          + Report-Denied
    (--) Expired-Token       -> Failed
          + Report-Expired
    (--) Request-Failed      -> Failed
          + Report-Error

Authorized:
    (--) Sign-Out            -> Idle
          + Discard-Tokens

Failed:
    (--) Start               -> Requesting-Code
          + Request-Device-Code

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
