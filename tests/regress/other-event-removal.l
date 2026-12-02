-source=oth
Start:
    (--) Ok -> Run
          + Get-Input
Run:
    (--) Go -> Run
          + Get-Input
    (--) $other -> Run
          + Report
Defaults:
    (--) Quit ->
          + Terminate-The-Program
