-source=turnstile
-schema=lrschema.py

After-Init:
    (--) Ok                 -> Locked
          + Get-Next-Input
          + Tally-Input

Locked:
    (--) Coin               -> Unlocked
          + Count-Coin
          + Get-Next-Input
          + Tally-Input
    (--) Push               -> Locked
          + Count-Violation
          + Get-Next-Input
          + Tally-Input

Unlocked:
    (--) Coin               -> Unlocked
          + Count-Coin
          + Get-Next-Input
          + Tally-Input
    (--) Push               -> Locked
          + Get-Next-Input
          + Tally-Input

Defaults:
    (--) Quit               ->
          + Terminate-The-Program
    (--) Error              ->
          + Report-Bad-Input
          + Get-Next-Input
          + Tally-Input
