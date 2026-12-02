-source=login_mfa

!  Sign-in with a password and a second factor, with lock-out after too
!  many wrong codes.  Count-Bad-Code raises Too-Many-Attempts.

After-Init:
    (--) Ok                  -> Logged-Out

Logged-Out:
    (--) Submit-Credentials  -> Checking-Password
          + Check-Password

Checking-Password:
    (--) Password-Ok         -> Awaiting-Second-Factor
          + Issue-Challenge
    (--) Password-Bad        -> Logged-Out
          + Show-Login-Error

Awaiting-Second-Factor:
    (--) Code-Submitted      -> Verifying-Code
          + Verify-Code
    (--) Cancel              -> Logged-Out
          + Drop-Challenge

Verifying-Code:
    (--) Code-Ok             -> Logged-In
          + Create-Session
    (--) Code-Bad            -> Awaiting-Second-Factor
          + Count-Bad-Code
    (--) Too-Many-Attempts   -> Locked-Out
          + Start-Lock-Timer
          + Notify-User

Locked-Out:
    (--) Lock-Timer-Elapsed  -> Logged-Out
          + Clear-Attempts

Logged-In:
    (--) Logout              -> Logged-Out
          + Destroy-Session
    (--) Session-Expired     -> Logged-Out
          + Destroy-Session
          + Show-Expired-Notice

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
