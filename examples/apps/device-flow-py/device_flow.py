#!/usr/bin/env python3
"""OAuth 2.0 device authorization grant (RFC 8628), client side.

    device_flow.py [--base URL] [--client-id ID] [--tokens FILE] [EVENT ...]

Asks the authorization server for a device code, shows the user code, polls
the token endpoint at the server's pace (adding 5 seconds on slow_down) and
stores the tokens. Extra arguments are user events fed in order: `Cancel`
while waiting, `Sign-Out` once authorized. The dialog in
oauth_device_flow.l decides what happens next; the functions below do the
work. Standard library only.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import device_flow_fsm as lr      # Dialog data and interpreter

# The program's data. Tests replace `sleep` and `out`.
base = "http://127.0.0.1:8080"
client_id = "demo-client"
token_file = "tokens.json"
sleep = time.sleep
out = sys.stdout
user_events = []        # what the user does, in order
device = {}             # the last device authorization response
interval = 5            # seconds between polls
timer_armed = False
tokens = None
error = ""


def say(text):
    print(text, file=out)


def post(path, fields):
    """POST a form, return (status, json). Network failures give (0, {})."""
    data = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(base + path, data=data)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:     # RFC 8628 reports pending etc. as 400
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}
    except (urllib.error.URLError, OSError, ValueError):
        return 0, {}


def main(argv=None):
    global base, client_id, token_file, user_events
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=base)
    p.add_argument("--client-id", default=client_id)
    p.add_argument("--tokens", default=token_file)
    p.add_argument("events", nargs="*")
    a = p.parse_args(argv)
    base, client_id, token_file = a.base.rstrip("/"), a.client_id, a.tokens
    user_events = ["Start"] + a.events
    lr.run(globals())


#########################   INITIALISE THE PROGRAM   ##########################

def initialise_the_program():
    global timer_armed, tokens, error, interval, device
    timer_armed, tokens, error, interval, device = False, None, "", 5, {}
    lr.the_next_event = lr.ok_event


###########################   GET EXTERNAL EVENT   ############################

def get_external_event():
    """The poll timer is an input like any other: when it is armed and the user
    has not just cancelled, wait out the interval and report Poll-Timer."""
    global timer_armed
    wanted = user_events[0].lower() if user_events else ""
    if timer_armed and wanted != "cancel":
        sleep(interval)
        timer_armed = False
        lr.the_next_event = lr.poll_timer_event
        return
    timer_armed = False
    while True:
        name = user_events.pop(0) if user_events else "Quit"
        ev = getattr(lr, name.lower().replace("-", "_") + "_event", None)
        if ev is None:
            raise SystemExit("unknown event: " + name)
        # Ask the dialog's own tables whether this state takes the event
        # (directly or through the defaults state); skip it if not.
        if lr.LR_action[lr.LR_state][ev] or lr.LR_action[lr.LR_defaults_state][ev]:
            lr.the_next_event = ev
            return
        print("ignored %s: not possible now" % name, file=sys.stderr)


#########################   TERMINATE THE PROGRAM   ###########################

def terminate_the_program():
    lr.the_next_event = lr.terminate_event


###########################   REQUEST DEVICE CODE   ###########################

def request_device_code():
    global device, interval, error
    status, body = post("/device", {"client_id": client_id})
    need = ("device_code", "user_code", "verification_uri")
    if status != 200 or not all(k in body for k in need):
        error = "device authorization failed (%s)" % (status or "no response")
        lr.the_next_event = lr.request_failed_event
        return
    device = body
    interval = int(body.get("interval", 5))
    lr.the_next_event = lr.code_received_event


##############################   SHOW USER CODE   #############################

def show_user_code():
    say("Go to %s and enter %s" % (device["verification_uri"], device["user_code"]))


#############################   START POLL TIMER   ############################

def start_poll_timer():
    global timer_armed
    timer_armed = True


#############################   STOP POLL TIMER   #############################

def stop_poll_timer():
    global timer_armed
    timer_armed = False
    say("cancelled")


###########################   POLL TOKEN ENDPOINT   ###########################

def poll_token_endpoint():
    global tokens, error
    status, body = post("/token", {
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        "device_code": device["device_code"], "client_id": client_id})
    if status == 200 and "access_token" in body:
        tokens = body
        lr.the_next_event = lr.access_granted_event
        return
    code = body.get("error") if isinstance(body, dict) else None
    events = {"authorization_pending": lr.authorization_pending_event,
              "slow_down": lr.slow_down_event,
              "access_denied": lr.access_denied_event,
              "expired_token": lr.expired_token_event}
    if status == 400 and code in events:
        lr.the_next_event = events[code]
        return
    error = "token endpoint failed (%s %s)" % (status or "no response", code or "")
    lr.the_next_event = lr.request_failed_event


##########################   INCREASE POLL INTERVAL   #########################

def increase_poll_interval():
    global interval
    interval += 5               # RFC 8628 section 3.5


###############################   STORE TOKENS   ##############################

def store_tokens():
    fd = os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(tokens, f)
    say("signed in")


##############################   DISCARD TOKENS   #############################

def discard_tokens():
    global tokens
    tokens = None
    try:
        os.remove(token_file)
    except FileNotFoundError:
        pass
    say("signed out")


##############################   REPORT DENIED   ##############################

def report_denied():
    say("denied: the user refused access")


##############################   REPORT EXPIRED   #############################

def report_expired():
    say("expired: the code was not entered in time")


###############################   REPORT ERROR   ##############################

def report_error():
    say("error: " + error)


if __name__ == "__main__":
    main()
