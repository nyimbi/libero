-source=canary_rollout

!  A feature flag rolled out in stages with automatic rollback when the
!  health check turns bad.

After-Init:
    (--) Ok                  -> Off

Off:
    (--) Start-Rollout       -> Canary
          + Enable-For-One-Percent
          + Start-Health-Window

Canary:
    (--) Health-Good         -> Ramping
          + Raise-Percentage
          + Start-Health-Window
    (--) Health-Bad          -> Rolled-Back
          + Disable-Flag
          + Page-On-Call
    (--) Abort               -> Off
          + Disable-Flag

Ramping:
    (--) Health-Good         -> Ramping
          + Raise-Percentage
          + Start-Health-Window
    (--) Fully-Enabled       -> Full
          + Announce-Complete
    (--) Health-Bad          -> Rolled-Back
          + Disable-Flag
          + Page-On-Call
    (--) Abort               -> Off
          + Disable-Flag

Full:
    (--) Retire-Flag         -> Off
          + Remove-Flag-Code

Rolled-Back:
    (--) Start-Rollout       -> Canary
          + Enable-For-One-Percent
          + Start-Health-Window

Defaults:
    (--) Quit                ->
          + Terminate-The-Program
