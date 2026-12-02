-source=ss
Start:
    (--) Ok -> Child
          + Get-Input
Parent:
    (--) Stop ->
          + Terminate-The-Program
Child:
    <Parent>
