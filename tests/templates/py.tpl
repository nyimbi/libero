<DATA>
import os
_script = [int(x) for x in os.environ.get("LR_SCRIPT", "").split(",") if x]
<END>
<Initialise-The-Program>
    if os.environ.get("LR_INIT"):
        lr.the_next_event = int(os.environ["LR_INIT"])
<END>
<Get-External-Event>
    lr.the_next_event = _script.pop(0) if _script else lr.terminate_event
<END>
