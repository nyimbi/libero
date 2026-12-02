"""Module functions for payment_intent.l. They read and write `ctx` (a payment
record) and never do I/O; the service performs the calls these states owe."""
import re

import engine
import payment_intent_fsm as lr

ctx = None              # the instance being stepped; set by engine.Dialog.step
_start = (0, 0)         # (state number, event number) for this step



WEBHOOK = {"authorised": "payment_intent.succeeded", "declined": "payment_intent.payment_failed",
           "challenge_failed": "payment_intent.payment_failed", "cancel": "payment_intent.canceled",
           "challenge_timed_out": "payment_intent.canceled", "refund_requested": "refund.created"}


#########################   INITIALISE THE PROGRAM   ##########################

def initialise_the_program():
    lr.LR_state, lr.the_next_event = _start

###########################   GET EXTERNAL EVENT   ############################

def get_external_event():
    raise engine.Stop()      # one event per step: when the chain ends, stop

#########################   TERMINATE THE PROGRAM   ###########################

def terminate_the_program():
    lr.the_next_event = lr.terminate_event

#############################   VALIDATE METHOD   #############################

def validate_method():
    token = ctx.data.get("token")
    if not isinstance(token, str) or not re.fullmatch(r"tok_[a-z0-9_]{2,40}", token):
        raise engine.Rejected(422, "invalid_payment_method", "token must look like tok_...")
    ctx.token, ctx.last4 = token, token[-4:]

###############################   VOID INTENT   ###############################

def void_intent():
    ctx.voided_at = ctx.now

###########################   SUBMIT TO PROCESSOR   ###########################

def submit_to_processor():
    ctx.submissions += 1                 # the processor's idempotency key is <id>:<submissions>
    ctx.psp_attempts = 0
    ctx.next_psp_at = ctx.now             # a call is due now
    ctx.challenge_passed = ctx.chain[0] == "challenge_passed"

##############################   OPEN CHALLENGE   #############################

def open_challenge():
    ctx.challenge_deadline = ctx.now + ctx.cfg.challenge_ttl

##############################   CAPTURE FUNDS   ##############################

def capture_funds():
    ctx.captured = ctx.amount
    ctx.psp_ref = ctx.data.get("psp_ref")

##############################   RECORD DECLINE   #############################

def record_decline():
    ctx.decline_reason = ctx.data.get("reason") or (
        "authentication_failed" if ctx.chain[0] == "challenge_failed" else "card_declined")

##########################   RECORD PROCESSOR ERROR   #########################

def record_processor_error():
    ctx.decline_reason = "processor_unavailable"

##############################   CREATE REFUND   ##############################

def create_refund():
    amount = ctx.data.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise engine.Rejected(422, "invalid_amount", "amount must be a positive integer")
    if amount > ctx.captured - ctx.refunded:
        raise engine.Rejected(422, "refund_exceeds_captured", "only %d left to refund" % (ctx.captured - ctx.refunded))
    ctx.refunded += amount
    ctx.last_refund = amount

###############################   SEND WEBHOOK   ##############################

def send_webhook():
    ctx.outbox(WEBHOOK[ctx.chain[0]])        # same transaction as the state change

