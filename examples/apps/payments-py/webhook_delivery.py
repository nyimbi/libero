"""Module functions for webhook_delivery.l. Timing lives here (backoff), the HTTP
post lives in the service worker."""
import re

import engine
import webhook_delivery_fsm as lr

ctx = None              # the instance being stepped; set by engine.Dialog.step
_start = (0, 0)         # (state number, event number) for this step


#########################   INITIALISE THE PROGRAM   ##########################

def initialise_the_program():
    lr.LR_state, lr.the_next_event = _start

###########################   GET EXTERNAL EVENT   ############################

def get_external_event():
    raise engine.Stop()      # one event per step: when the chain ends, stop

#########################   TERMINATE THE PROGRAM   ###########################

def terminate_the_program():
    lr.the_next_event = lr.terminate_event

##############################   RECORD SUCCESS   #############################

def record_success():
    ctx.last_status = "delivered"

##############################   RECORD FAILURE   #############################

def record_failure():
    ctx.last_status = "gave_up" if "gave_up" in ctx.chain else (ctx.data.get("reason") or "rejected")

##############################   RESET ATTEMPTS   #############################

def reset_attempts():
    ctx.attempts = 0

##############################   SCHEDULE RETRY   #############################

def schedule_retry():
    if ctx.attempts >= ctx.cfg.delivery_max_attempts:
        engine.emit(lr, ctx, "gave_up")
        return
    delay = min(ctx.cfg.delivery_cap, ctx.cfg.delivery_base * 2 ** (ctx.attempts - 1))
    ctx.next_at = ctx.now + delay + ctx.cfg.jitter(delay)
    ctx.last_status = ctx.data.get("reason") or "retrying"

