-source=deadend
After-Init:
    (--) Ok             -> Work
Work:
    (--) Finish         -> Stuck
    (--) Quit           ->
          + Terminate-The-Program
Stuck:
