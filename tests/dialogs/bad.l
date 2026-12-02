-source=bad
Start:
    (--) Go             -> Middle
          + Dialog-Call
          + Get-Input
Middle:
    (--) Go             -> Trap
          + Get-Input
    (--) Quit           ->
          + Terminate-The-Program
Trap:
    (--) Go             -> Trap
          + Get-Input
Orphan:
    (--) Go             -> Middle
          + Get-Input

Defaults:
    (--) Go             -> Defaults
          + Get-Input
