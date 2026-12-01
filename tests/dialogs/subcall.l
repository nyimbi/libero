-source=subcall

After-Init:
    (--) Ok                 -> Outer
          + Note-Start

Outer:
    (--) Go                 -> Inner
          + Dialog-Call
          + Note-Enter
    (--) Return             -> Outer
          + Note-Back
    (--) Quit               ->
          + Terminate-The-Program

Inner:
    (--) Done               -> Inner
          + Note-Leave
          + Dialog-Return

Defaults:
    (--) Error              ->
          + Note-Error
