#!/usr/bin/env python3
"""A payments API on two Libero dialogs, backed by SQLite (standard library only).

    service.py --db payments.db --psp-url URL [--webhook-url URL --webhook-secret S]
               [--listen HOST:PORT] [--challenge-ttl SECONDS]

Endpoints (JSON; POSTs accept an Idempotency-Key header):
    POST /v1/intents                      {"amount": 1000, "currency": "usd"}
    GET  /v1/intents/{id}
    POST /v1/intents/{id}/payment_method  {"token": "tok_..."}
    POST /v1/intents/{id}/confirm
    POST /v1/intents/{id}/challenge       {"passed": true}
    POST /v1/intents/{id}/cancel
    POST /v1/intents/{id}/refunds         {"amount": 400}
    GET  /v1/deliveries?intent={id}       POST /v1/deliveries/{n}/redeliver

How it fits together
  * payment_intent.l and webhook_delivery.l are stored dialog instances: a row
    holds the state number, `engine.Dialog.step` feeds it one event.
  * A request becomes an event; the dialog says whether it is allowed (409 with
    the allowed events if not). The state change, the history row and any
    webhook rows commit in one transaction.
  * Some states owe work: Processing owes a call to the payment processor,
    Attempting owes a webhook POST, Waiting owes a timer. `Service.work_once`
    finds those rows and does the I/O outside any transaction, then feeds the
    outcome back as an event. Because the debt is in the database, a crash
    between the call and the commit just means the call is made again, and the
    processor's idempotency key (<intent id>:<submission number>) makes that safe.
"""
import argparse
import hashlib
import hmac
import json
import os
import random
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import engine
import payment_intent
import payment_intent_fsm
import webhook_delivery
import webhook_delivery_fsm

INTENTS = engine.Dialog(payment_intent_fsm, payment_intent)
DELIVERIES = engine.Dialog(webhook_delivery_fsm, webhook_delivery)
CLIENT_EVENTS = {"method_attached", "confirm", "cancel", "challenge_passed", "challenge_failed", "refund_requested"}
START_STATE = INTENTS.state_number["requires_payment_method"]
FIRST_ATTEMPT = DELIVERIES.state_number["attempting"]


@dataclass
class Config:
    db: str = "payments.db"
    psp_url: str = "http://127.0.0.1:9000"
    webhook_url: str = ""
    webhook_secret: str = ""
    challenge_ttl: float = 900.0
    psp_max_attempts: int = 3
    psp_backoff: float = 1.0
    delivery_base: float = 1.0
    delivery_cap: float = 3600.0
    delivery_max_attempts: int = 6
    jitter: object = field(default=lambda delay: random.uniform(0, delay / 4))
    http_timeout: float = 5.0


SCHEMA = """
CREATE TABLE IF NOT EXISTS intents (
  id TEXT PRIMARY KEY, state INTEGER NOT NULL, amount INTEGER NOT NULL, currency TEXT NOT NULL,
  token TEXT, last4 TEXT, psp_ref TEXT, submissions INTEGER NOT NULL DEFAULT 0,
  psp_attempts INTEGER NOT NULL DEFAULT 0, next_psp_at REAL, challenge_passed INTEGER NOT NULL DEFAULT 0,
  challenge_deadline REAL, captured INTEGER NOT NULL DEFAULT 0, refunded INTEGER NOT NULL DEFAULT 0,
  decline_reason TEXT, voided_at REAL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS history (
  intent_id TEXT NOT NULL, seq INTEGER NOT NULL, at REAL NOT NULL, events TEXT NOT NULL, state INTEGER NOT NULL,
  PRIMARY KEY (intent_id, seq));
CREATE TABLE IF NOT EXISTS refunds (
  id INTEGER PRIMARY KEY AUTOINCREMENT, intent_id TEXT NOT NULL, amount INTEGER NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS deliveries (
  id INTEGER PRIMARY KEY AUTOINCREMENT, intent_id TEXT NOT NULL, type TEXT NOT NULL, body TEXT NOT NULL,
  state INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, next_at REAL, last_status TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS idem (
  key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, status INTEGER NOT NULL, body TEXT NOT NULL);
"""


class Ctx:
    """The record a module sees: a row's columns as attributes, plus what the step needs."""

    def __init__(self, row, cfg, now, tx, data):
        self.__dict__.update(row)
        self.cfg, self.now, self.tx, self.data, self.chain = cfg, now, tx, data or {}, []
        self._columns = list(row)


class IntentCtx(Ctx):
    last_refund = 0

    def __init__(self, *a):
        super().__init__(*a)
        self.webhooks = []

    def snapshot(self):
        return {"id": self.id, "state": INTENTS.state_name[self.state], "amount": self.amount,
                "currency": self.currency, "captured": self.captured, "refunded": self.refunded,
                "decline_reason": self.decline_reason}

    def outbox(self, event_type):
        """Called by a module: ask for a webhook. It is written after the step, so it
        describes the state the payment ended in, in the same transaction."""
        self.webhooks.append(event_type)

    def write_webhooks(self):
        for event_type in self.webhooks:
            snap = self.snapshot()
            if self.last_refund:
                snap["refund_amount"] = self.last_refund
            body = json.dumps({"id": "evt_" + uuid.uuid4().hex[:16], "type": event_type, "created": self.now,
                               "data": snap}, sort_keys=True)
            self.tx.execute("INSERT INTO deliveries(intent_id,type,body,state,next_at,created) VALUES(?,?,?,?,?,?)",
                            (self.id, event_type, body, FIRST_ATTEMPT, self.now, self.now))


class Service:
    def __init__(self, cfg, clock=time.time):
        self.cfg, self.clock = cfg, clock
        self.idem_lock = threading.Lock()
        db = sqlite3.connect(cfg.db, timeout=30)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)         # outside tx(): executescript commits by itself
        finally:
            db.close()

    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.cfg.db, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    # ---- the stored dialog step -------------------------------------------------

    def _apply(self, db, dialog, ctx_class, table, key, event, data, now):
        row = db.execute("SELECT * FROM %s WHERE id=?" % table, (key,)).fetchone()
        if row is None:
            raise engine.Rejected(404, "not_found")
        ctx = ctx_class(dict(row), self.cfg, now, db, data)
        new_state, chain = dialog.step(row["state"], event, ctx)
        cols = [c for c in ctx._columns if c != "id"]
        ctx.state = new_state
        db.execute("UPDATE %s SET %s WHERE id=?" % (table, ",".join(c + "=?" for c in cols)),
                   [getattr(ctx, c) for c in cols] + [key])
        return ctx, chain

    def apply_intent(self, intent_id, event, data=None, now=None):
        now = self.clock() if now is None else now
        with self.tx() as db:
            ctx, chain = self._apply(db, INTENTS, IntentCtx, "intents", intent_id, event, data, now)
            seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM history WHERE intent_id=?", (intent_id,)).fetchone()[0]
            db.execute("INSERT INTO history VALUES(?,?,?,?,?)", (intent_id, seq, now, json.dumps(chain), ctx.state))
            if ctx.last_refund:
                db.execute("INSERT INTO refunds(intent_id,amount,at) VALUES(?,?,?)", (intent_id, ctx.last_refund, now))
            ctx.write_webhooks()
            return self._view(db, intent_id)

    def _apply_delivery(self, delivery_id, event, data=None, now=None):
        now = self.clock() if now is None else now
        with self.tx() as db:
            self._apply(db, DELIVERIES, Ctx, "deliveries", delivery_id, event, data, now)

    # ---- reads ------------------------------------------------------------------

    def _view(self, db, intent_id, history=False):
        r = db.execute("SELECT * FROM intents WHERE id=?", (intent_id,)).fetchone()
        if r is None:
            raise engine.Rejected(404, "not_found")
        v = {"id": r["id"], "state": INTENTS.state_name[r["state"]], "amount": r["amount"], "currency": r["currency"],
             "payment_method": {"last4": r["last4"]} if r["last4"] else None, "captured": r["captured"],
             "refunded": r["refunded"], "decline_reason": r["decline_reason"],
             "allowed_events": INTENTS.allowed(r["state"], CLIENT_EVENTS)}
        if history:
            v["history"] = [{"events": json.loads(h["events"]), "state": INTENTS.state_name[h["state"]]}
                            for h in db.execute("SELECT * FROM history WHERE intent_id=? ORDER BY seq", (intent_id,))]
        return v

    def get_intent(self, intent_id):
        with self.tx() as db:
            return self._view(db, intent_id, history=True)

    def deliveries(self, intent_id):
        with self.tx() as db:
            return [{"id": d["id"], "type": d["type"], "state": DELIVERIES.state_name[d["state"]],
                     "attempts": d["attempts"], "next_at": d["next_at"], "last_status": d["last_status"]}
                    for d in db.execute("SELECT * FROM deliveries WHERE intent_id=? ORDER BY id", (intent_id,))]

    # ---- writes -----------------------------------------------------------------

    def create_intent(self, body):
        amount, currency = body.get("amount"), body.get("currency")
        if not isinstance(amount, int) or isinstance(amount, bool) or not 0 < amount <= 99_999_999:
            raise engine.Rejected(422, "invalid_amount", "amount must be an integer number of minor units")
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
            raise engine.Rejected(422, "invalid_currency", "currency must be a 3-letter code")
        iid, now = "pi_" + uuid.uuid4().hex[:20], self.clock()
        with self.tx() as db:
            db.execute("INSERT INTO intents(id,state,amount,currency,created) VALUES(?,?,?,?,?)",
                       (iid, START_STATE, amount, currency.lower(), now))
            db.execute("INSERT INTO history VALUES(?,?,?,?,?)", (iid, 1, now, json.dumps(["created"]), START_STATE))
            return self._view(db, iid)

    # ---- the worker: pay the debts the states owe --------------------------------

    def work_once(self, now=None):
        """Does every piece of I/O that is due at `now`. Returns how many things it did."""
        now = self.clock() if now is None else now
        done = 0
        with self.tx() as db:
            expired = [r["id"] for r in db.execute(
                "SELECT id FROM intents WHERE state=? AND challenge_deadline<=?",
                (INTENTS.state_number["requires_action"], now))]
            due_psp = [dict(r) for r in db.execute(
                "SELECT * FROM intents WHERE state=? AND next_psp_at<=?", (INTENTS.state_number["processing"], now))]
            waiting = [r["id"] for r in db.execute(
                "SELECT id FROM deliveries WHERE state=? AND next_at<=?", (DELIVERIES.state_number["waiting"], now))]
        for iid in expired:
            self._try(self.apply_intent, iid, "challenge_timed_out", None, now)
            done += 1
        for row in due_psp:
            self._call_processor(row, now)
            done += 1
        for did in waiting:
            self._try(self._apply_delivery, did, "timer_fired", None, now)
            done += 1
        with self.tx() as db:
            due_hooks = [dict(r) for r in db.execute(
                "SELECT * FROM deliveries WHERE state=?", (DELIVERIES.state_number["attempting"],))]
        for d in due_hooks:
            self._post_webhook(d, now)
            done += 1
        return done

    @staticmethod
    def _try(fn, *args):
        try:
            return fn(*args)
        except (engine.NotAllowed, engine.Rejected):
            return None          # another worker or a request got there first: nothing owed any more

    def _call_processor(self, row, now):
        key = "%s:%d" % (row["id"], row["submissions"])
        body = json.dumps({"amount": row["amount"], "currency": row["currency"], "token": row["token"],
                           "challenge_passed": bool(row["challenge_passed"])}).encode()
        req = urllib.request.Request(self.cfg.psp_url + "/charges", data=body, headers={
            "Content-Type": "application/json", "Idempotency-Key": key})
        outcome, data = None, {}
        try:
            with urllib.request.urlopen(req, timeout=self.cfg.http_timeout) as r:
                reply = json.loads(r.read())
            outcome = {"authorised": "authorised", "declined": "declined",
                       "requires_action": "authentication_required"}.get(reply.get("status"))
            data = {"psp_ref": reply.get("ref"), "reason": reply.get("reason")}
        except (urllib.error.URLError, OSError, ValueError):
            outcome = None       # unreachable, 5xx or nonsense: the call may or may not have happened
        if os.environ.get("CRASH_AFTER_PSP"):
            os._exit(7)          # test hook: die after the call, before recording it
        if outcome:
            self._try(self.apply_intent, row["id"], outcome, data, now)
            return
        attempts = row["psp_attempts"] + 1
        if attempts >= self.cfg.psp_max_attempts:
            self._try(self.apply_intent, row["id"], "processor_unavailable", None, now)
        else:
            with self.tx() as db:
                db.execute("UPDATE intents SET psp_attempts=?, next_psp_at=? WHERE id=? AND state=?",
                           (attempts, now + self.cfg.psp_backoff * 2 ** (attempts - 1), row["id"], row["state"]))

    def _post_webhook(self, d, now):
        if not self.cfg.webhook_url:
            self._try(self._apply_delivery, d["id"], "fatal_error", {"reason": "no_endpoint"}, now)
            return
        with self.tx() as db:
            db.execute("UPDATE deliveries SET attempts=attempts+1 WHERE id=?", (d["id"],))
        ts = str(int(now))
        sig = hmac.new(self.cfg.webhook_secret.encode(), (ts + "." + d["body"]).encode(), hashlib.sha256).hexdigest()
        req = urllib.request.Request(self.cfg.webhook_url, data=d["body"].encode(), headers={
            "Content-Type": "application/json", "X-Signature": "t=%s,v1=%s" % (ts, sig),
            "X-Delivery-Id": str(d["id"])})
        try:
            with urllib.request.urlopen(req, timeout=self.cfg.http_timeout) as r:
                status = r.status
        except urllib.error.HTTPError as e:
            status = e.code
        except (urllib.error.URLError, OSError):
            status = 0
        if 200 <= status < 300:
            event, data = "response_ok", None
        elif status in (0, 408, 429) or status >= 500:
            event, data = "retryable_error", {"reason": "http_%d" % status if status else "unreachable"}
        else:
            event, data = "fatal_error", {"reason": "http_%d" % status}
        self._try(self._apply_delivery, d["id"], event, data, now)

    def redeliver(self, delivery_id):
        self._apply_delivery(delivery_id, "redeliver")

    def run_worker(self, stop, interval=0.05):
        while not stop.is_set():
            try:
                self.work_once()
            except Exception as e:                      # keep the worker alive; report and go on
                print("worker error: %r" % (e,), file=sys.stderr)
            stop.wait(interval)

    # ---- idempotent POST wrapper ---------------------------------------------------

    def idempotent(self, key, fingerprint, fn):
        """Replays the stored response for a repeated key; refuses a reused key with different input."""
        if not key:
            return fn()
        with self.idem_lock:
            with self.tx() as db:
                r = db.execute("SELECT * FROM idem WHERE key=?", (key,)).fetchone()
            if r:
                if r["fingerprint"] != fingerprint:
                    return 422, {"error": "idempotency_key_reused"}, {}
                return r["status"], json.loads(r["body"]), {"Idempotent-Replayed": "true"}
            try:
                status, body, headers = fn()
            except (engine.Rejected, engine.NotAllowed) as e:
                status, body = error_response(e)
                headers = {}
            if status < 500:
                with self.tx() as db:
                    db.execute("INSERT INTO idem VALUES(?,?,?,?)", (key, fingerprint, status, json.dumps(body)))
            return status, body, headers


# ---- HTTP ------------------------------------------------------------------------------

def error_response(e):
    if isinstance(e, engine.NotAllowed):
        return 409, {"error": "not_allowed", "state": e.state, "event": e.event,
                     "allowed_events": [x for x in e.allowed if x in CLIENT_EVENTS]}
    return e.status, {"error": e.code, "message": e.message}


ACTIONS = {"payment_method": "method_attached", "confirm": "confirm", "cancel": "cancel", "refunds": "refund_requested"}


def make_handler(svc):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, status, body, headers=None):
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 65536:
                raise engine.Rejected(413, "body_too_large")
            raw = self.rfile.read(n) if n else b""
            if not raw:
                return {}, b""
            try:
                v = json.loads(raw)
            except ValueError:
                raise engine.Rejected(400, "invalid_json")
            if not isinstance(v, dict):
                raise engine.Rejected(400, "invalid_json", "body must be an object")
            return v, raw

        def _run(self, fn):
            try:
                self._send(*fn())
            except (engine.Rejected, engine.NotAllowed) as e:
                self._send(*error_response(e))
            except Exception as e:                       # noqa: BLE001
                print("error: %r" % (e,), file=sys.stderr)
                self._send(500, {"error": "internal"})

        def do_GET(self):
            parts = self.path.split("?")[0].strip("/").split("/")
            if len(parts) == 3 and parts[:2] == ["v1", "intents"]:
                return self._run(lambda: (200, svc.get_intent(parts[2]), {}))
            if parts == ["v1", "deliveries"] and "intent=" in self.path:
                iid = self.path.split("intent=", 1)[1].split("&")[0]
                return self._run(lambda: (200, {"deliveries": svc.deliveries(iid)}, {}))
            self._send(404, {"error": "not_found"})

        def do_POST(self):
            parts = self.path.strip("/").split("/")

            def go():
                data, raw = self._body()
                key = self.headers.get("Idempotency-Key")
                fp = hashlib.sha256(self.path.encode() + b"\n" + raw).hexdigest()
                return svc.idempotent(key, fp, lambda: self._dispatch(parts, data))
            self._run(go)

        def _dispatch(self, parts, data):
            if parts == ["v1", "intents"]:
                return 201, svc.create_intent(data), {}
            if len(parts) == 4 and parts[:2] == ["v1", "intents"]:
                iid, action = parts[2], parts[3]
                if action == "challenge":
                    if not isinstance(data.get("passed"), bool):
                        raise engine.Rejected(422, "invalid_request", "passed must be true or false")
                    event = "challenge_passed" if data["passed"] else "challenge_failed"
                elif action in ACTIONS:
                    event = ACTIONS[action]
                else:
                    raise engine.Rejected(404, "not_found")
                view = svc.apply_intent(iid, event, data)
                return (201 if action == "refunds" else 202 if view["state"] == "processing" else 200), view, {}
            if len(parts) == 4 and parts[:2] == ["v1", "deliveries"] and parts[3] == "redeliver":
                svc.redeliver(int(parts[2]))
                return 202, {"ok": True}, {}
            raise engine.Rejected(404, "not_found")
    return H


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="payments.db")
    p.add_argument("--psp-url", required=True)
    p.add_argument("--webhook-url", default="")
    p.add_argument("--webhook-secret", default="")
    p.add_argument("--listen", default="127.0.0.1:8080")
    p.add_argument("--challenge-ttl", type=float, default=900.0)
    a = p.parse_args(argv)
    cfg = Config(db=a.db, psp_url=a.psp_url.rstrip("/"), webhook_url=a.webhook_url, webhook_secret=a.webhook_secret,
                 challenge_ttl=a.challenge_ttl)
    svc = Service(cfg)
    host, port = a.listen.rsplit(":", 1)
    httpd = ThreadingHTTPServer((host, int(port)), make_handler(svc))
    stop = threading.Event()
    threading.Thread(target=svc.run_worker, args=(stop,), daemon=True).start()
    print("listening %s:%d" % httpd.server_address[:2], flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    stop.set()


if __name__ == "__main__":
    main()
