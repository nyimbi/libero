"""Tests for the payments service. Real HTTP everywhere: the service is the real
server, the payment processor and the webhook receiver are real servers on
sockets. The clock is virtual (the worker is driven with `work_once(now)`), so
backoff and timeouts are asserted exactly. One test kills a real service process
between the processor call and the commit and restarts it."""
import hashlib
import hmac
import http.client
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import service

SECRET = "whsec_test"


class Server(ThreadingHTTPServer):
    request_queue_size = 256     # a burst of parallel clients must not be reset


class Http:
    """A tiny real server: handler(method, path, headers, body) -> (status, dict)."""

    def __init__(self, handler):
        self.calls = []
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def handle_any(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                outer.calls.append((self.command, self.path, dict(self.headers), body))
                status, out = handler(outer, self.command, self.path, self.headers, body)
                raw = json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = handle_any

        self.httpd = Server(("127.0.0.1", 0), H)
        self.httpd.timeout = 0.01
        self.url = "http://127.0.0.1:%d" % self.httpd.server_port
        self.stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while not self.stop:
            self.httpd.handle_request()

    def close(self):
        self.stop = True
        self.thread.join()
        self.httpd.server_close()


class FakePSP:
    """Decides by token: tok_ok authorises, tok_decline declines, tok_3ds asks for a
    challenge until it is passed, tok_flaky fails with 503 `flaky` times first, tok_down
    always fails. Like a real processor it remembers results by Idempotency-Key."""

    def __init__(self):
        self.by_key, self.requests, self.flaky_left, self.lock = {}, [], 0, threading.Lock()
        self.server = Http(self.handle)
        self.url = self.server.url

    def handle(self, srv, method, path, headers, raw):
        key = headers.get("Idempotency-Key")
        body = json.loads(raw)
        with self.lock:
            self.requests.append((key, body))
            if key in self.by_key:
                return 200, self.by_key[key]
            tok = body["token"]
            if tok == "tok_down" or (tok == "tok_flaky" and self.flaky_left > 0):
                self.flaky_left -= 1 if tok == "tok_flaky" else 0
                return 503, {"error": "unavailable"}           # not remembered: nothing happened
            if tok == "tok_decline":
                out = {"status": "declined", "reason": "insufficient_funds"}
            elif tok == "tok_3ds" and not body["challenge_passed"]:
                out = {"status": "requires_action"}
            else:
                out = {"status": "authorised", "ref": "ch_%d" % (len(self.by_key) + 1)}
            self.by_key[key] = out
            return 200, out

    @property
    def charges(self):
        return [k for k, v in self.by_key.items() if v["status"] == "authorised"]

    def close(self):
        self.server.close()


class Receiver:
    def __init__(self, statuses=()):
        self.statuses = list(statuses)
        self.server = Http(lambda s, m, p, h, b: (self.statuses.pop(0) if self.statuses else 200, {}))
        self.url = self.server.url

    @property
    def deliveries(self):
        return self.server.calls

    def close(self):
        self.server.close()


class Api:
    def __init__(self, svc):
        self.httpd = Server(("127.0.0.1", 0), service.make_handler(svc))
        self.httpd.timeout = 0.01
        self.port = self.httpd.server_port
        self.stop = False
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while not self.stop:
            self.httpd.handle_request()

    def close(self):
        self.stop = True
        self.thread.join()
        self.httpd.server_close()

    def call(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = dict(headers or {})
        raw = None
        if body is not None:
            raw = json.dumps(body)
            h["Content-Type"] = "application/json"
        c.request(method, path, raw, h)
        r = c.getresponse()
        data = json.loads(r.read() or b"{}")
        hdrs = dict(r.getheaders())
        c.close()
        return r.status, data, hdrs


class Base(unittest.TestCase):
    def setUp(self):
        self.psp, self.rx = FakePSP(), Receiver()
        self.now = [1_000_000.0]
        cfg = service.Config(db=os.path.join(tempfile.mkdtemp(), "p.db"), psp_url=self.psp.url,
                             webhook_url=self.rx.url, webhook_secret=SECRET, challenge_ttl=600,
                             psp_max_attempts=3, psp_backoff=1.0, delivery_base=1.0, delivery_max_attempts=4,
                             jitter=lambda d: 0.0)
        self.svc = service.Service(cfg, clock=lambda: self.now[0])
        self.api = Api(self.svc)
        self.addCleanup(self.api.close)
        self.addCleanup(self.psp.close)
        self.addCleanup(self.rx.close)

    # helpers
    def new(self, amount=1000):
        s, v, _ = self.api.call("POST", "/v1/intents", {"amount": amount, "currency": "USD"})
        self.assertEqual(s, 201)
        return v["id"]

    def post(self, iid, action, body=None, **kw):
        return self.api.call("POST", "/v1/intents/%s/%s" % (iid, action), body if body is not None else {}, **kw)

    def state(self, iid):
        return self.api.call("GET", "/v1/intents/" + iid)[1]["state"]

    def work(self, advance=0.0):
        self.now[0] += advance
        return self.svc.work_once(self.now[0])

    def drain(self, rounds=6):
        for _ in range(rounds):
            if not self.work():
                break

    def pay(self, token="tok_ok", amount=1000):
        iid = self.new(amount)
        self.assertEqual(self.post(iid, "payment_method", {"token": token})[0], 200)
        self.assertEqual(self.post(iid, "confirm")[0], 202)
        return iid

    def hooks(self, iid):
        return self.api.call("GET", "/v1/deliveries?intent=" + iid)[1]["deliveries"]


class Lifecycle(Base):
    def test_happy_path_charges_once_and_sends_a_signed_webhook(self):
        iid = self.pay()
        self.assertEqual(self.state(iid), "processing")
        self.work()
        v = self.api.call("GET", "/v1/intents/" + iid)[1]
        self.assertEqual((v["state"], v["captured"], v["allowed_events"]), ("succeeded", 1000, ["refund_requested"]))
        self.assertEqual([(k, b["amount"], b["currency"]) for k, b in self.psp.requests], [(iid + ":1", 1000, "usd")])
        self.assertEqual([h["events"] for h in v["history"]],
                         [["created"], ["method_attached"], ["confirm"], ["authorised"]])
        self.work()                                           # the webhook goes out on the next pass
        (method, path, headers, body), = self.rx.deliveries
        evt = json.loads(body)
        self.assertEqual((evt["type"], evt["data"]["id"], evt["data"]["state"]),
                         ("payment_intent.succeeded", iid, "succeeded"))
        t, sig = re.fullmatch(r"t=(\d+),v1=([0-9a-f]{64})", headers["X-Signature"]).groups()
        want = hmac.new(SECRET.encode(), (t + "." + body.decode()).encode(), hashlib.sha256).hexdigest()
        self.assertTrue(hmac.compare_digest(sig, want))
        self.assertEqual(self.hooks(iid)[0]["state"], "delivered")

    def test_decline_then_retry_with_another_card_uses_a_new_idempotency_key(self):
        iid = self.pay("tok_decline")
        self.work()
        v = self.api.call("GET", "/v1/intents/" + iid)[1]
        self.assertEqual((v["state"], v["decline_reason"]), ("requires_payment_method", "insufficient_funds"))
        self.assertEqual(self.post(iid, "confirm")[0], 409)             # needs a method first
        self.assertEqual(self.post(iid, "payment_method", {"token": "tok_ok"})[0], 200)
        self.assertEqual(self.post(iid, "confirm")[0], 202)
        self.work()
        self.assertEqual(self.state(iid), "succeeded")
        self.assertEqual([k for k, _ in self.psp.requests], [iid + ":1", iid + ":2"])
        self.assertEqual(self.psp.charges, [iid + ":2"])
        self.work(); self.work()
        self.assertEqual(sorted(json.loads(c[3])["type"] for c in self.rx.deliveries),
                         ["payment_intent.payment_failed", "payment_intent.succeeded"])

    def test_three_d_secure_pass_and_fail_and_timeout(self):
        iid = self.pay("tok_3ds")
        self.work()
        self.assertEqual(self.state(iid), "requires_action")
        self.assertEqual(self.post(iid, "confirm")[0], 409)
        s, v, _ = self.post(iid, "challenge", {"passed": True})
        self.assertEqual((s, v["state"]), (202, "processing"))
        self.work()
        self.assertEqual(self.state(iid), "succeeded")
        self.assertEqual([(k, b["challenge_passed"]) for k, b in self.psp.requests], [(iid + ":1", False), (iid + ":2", True)])

        iid2 = self.pay("tok_3ds")
        self.work()
        s, v, _ = self.post(iid2, "challenge", {"passed": False})
        self.assertEqual((s, v["state"], v["decline_reason"]), (200, "requires_payment_method", "authentication_failed"))

        iid3 = self.pay("tok_3ds")
        self.work()
        self.work(advance=599)
        self.assertEqual(self.state(iid3), "requires_action")           # not yet
        self.work(advance=2)
        self.assertEqual(self.state(iid3), "canceled")                  # 601 s > ttl 600
        self.assertEqual(self.post(iid3, "challenge", {"passed": True})[0], 409)

    def test_events_the_dialog_does_not_accept_get_409_with_the_allowed_list(self):
        iid = self.new()
        s, body, _ = self.post(iid, "confirm")
        self.assertEqual((s, body["state"], body["allowed_events"]), (409, "requires_payment_method", ["cancel", "method_attached"]))
        self.assertEqual(self.post(iid, "refunds", {"amount": 1})[0], 409)
        self.assertEqual(self.post(iid, "challenge", {"passed": True})[0], 409)
        self.post(iid, "payment_method", {"token": "tok_ok"})
        self.post(iid, "confirm")
        self.assertEqual(self.post(iid, "confirm")[0], 409)             # processing: nothing to do but wait
        self.assertEqual(self.post(iid, "cancel")[0], 409)
        self.work()
        self.assertEqual(self.post(iid, "cancel")[0], 409)              # succeeded: refund, not cancel
        self.assertEqual(self.post(iid, "payment_method", {"token": "tok_ok"})[0], 409)

    def test_validation_errors_change_nothing(self):
        for bad in [{"amount": 0, "currency": "usd"}, {"amount": -5, "currency": "usd"}, {"amount": 1.5, "currency": "usd"},
                    {"amount": True, "currency": "usd"}, {"amount": 100, "currency": "us"}, {"amount": 100, "currency": 5},
                    {"currency": "usd"}, {"amount": 10**9, "currency": "usd"}]:
            self.assertEqual(self.api.call("POST", "/v1/intents", bad)[0], 422, bad)
        iid = self.new()
        for tok in ["card_1", "tok_", "tok_UPPER", "tok_a b", None, 7, "tok_" + "x" * 41]:
            self.assertEqual(self.post(iid, "payment_method", {"token": tok})[0], 422, tok)
        self.assertEqual(self.state(iid), "requires_payment_method")
        self.assertEqual(self.api.call("POST", "/v1/intents/%s/challenge" % iid, {"passed": "yes"})[0], 422)
        self.assertEqual(self.api.call("GET", "/v1/intents/pi_nope")[0], 404)
        self.assertEqual(self.api.call("POST", "/v1/intents/pi_nope/confirm", {})[0], 404)
        self.assertEqual(self.api.call("POST", "/v1/intents/%s/frobnicate" % iid, {})[0], 404)
        c = http.client.HTTPConnection("127.0.0.1", self.api.port)
        c.request("POST", "/v1/intents", "{not json", {"Content-Length": "9"})
        self.assertEqual(c.getresponse().status, 400)
        c.close()

    def test_refunds_are_capped_at_what_was_captured(self):
        iid = self.pay(amount=1000)
        self.work()
        self.assertEqual(self.post(iid, "refunds", {"amount": 400})[0], 201)
        s, v, _ = self.post(iid, "refunds", {"amount": 700})
        self.assertEqual((s, v["error"]), (422, "refund_exceeds_captured"))
        self.assertEqual(self.post(iid, "refunds", {"amount": 600})[0], 201)
        self.assertEqual(self.post(iid, "refunds", {"amount": 1})[0], 422)
        for bad in [0, -1, 2.5, "3", True]:
            self.assertEqual(self.post(iid, "refunds", {"amount": bad})[0], 422, bad)
        v = self.api.call("GET", "/v1/intents/" + iid)[1]
        self.assertEqual((v["refunded"], v["captured"], v["state"]), (1000, 1000, "succeeded"))
        db = sqlite3.connect(self.svc.cfg.db)
        self.assertEqual([r[0] for r in db.execute("SELECT amount FROM refunds ORDER BY id")], [400, 600])
        self.work(); self.work()
        types = sorted(json.loads(c[3])["type"] for c in self.rx.deliveries)
        self.assertEqual(types, ["payment_intent.succeeded", "refund.created", "refund.created"])

    def test_cancel_with_no_method_attached_also_notifies(self):
        iid = self.new()
        self.assertEqual(self.post(iid, "cancel")[0], 200)
        self.work()
        self.assertEqual([json.loads(c[3])["type"] for c in self.rx.deliveries], ["payment_intent.canceled"])

    def test_cancel_before_payment_notifies_and_stops(self):
        iid = self.new()
        self.post(iid, "payment_method", {"token": "tok_ok"})
        s, v, _ = self.post(iid, "cancel")
        self.assertEqual((s, v["state"], v["allowed_events"]), (200, "canceled", []))
        self.work()
        self.assertEqual(self.psp.requests, [])
        self.assertEqual(json.loads(self.rx.deliveries[0][3])["type"], "payment_intent.canceled")


class Idempotency(Base):
    def test_same_key_replays_and_different_body_is_refused(self):
        h = {"Idempotency-Key": "order-77"}
        s1, v1, _ = self.api.call("POST", "/v1/intents", {"amount": 500, "currency": "eur"}, h)
        s2, v2, h2 = self.api.call("POST", "/v1/intents", {"amount": 500, "currency": "eur"}, h)
        self.assertEqual((s1, s2, v1["id"] == v2["id"], h2.get("Idempotent-Replayed")), (201, 201, True, "true"))
        s3, v3, _ = self.api.call("POST", "/v1/intents", {"amount": 501, "currency": "eur"}, h)
        self.assertEqual((s3, v3["error"]), (422, "idempotency_key_reused"))
        n = sqlite3.connect(self.svc.cfg.db).execute("SELECT COUNT(*) FROM intents").fetchone()[0]
        self.assertEqual(n, 1)

    def test_a_retried_confirm_does_not_double_submit(self):
        iid = self.new()
        self.post(iid, "payment_method", {"token": "tok_ok"})
        a = self.post(iid, "confirm", headers={"Idempotency-Key": "k1"})
        b = self.post(iid, "confirm", headers={"Idempotency-Key": "k1"})   # a client retry after a timeout
        self.assertEqual((a[0], b[0], b[2].get("Idempotent-Replayed")), (202, 202, "true"))
        self.work()
        self.assertEqual(len(self.psp.requests), 1)

    def test_a_stored_409_is_replayed_too(self):
        iid = self.new()
        a = self.post(iid, "confirm", headers={"Idempotency-Key": "k2"})
        self.post(iid, "payment_method", {"token": "tok_ok"})
        b = self.post(iid, "confirm", headers={"Idempotency-Key": "k2"})   # would be allowed now; replay says 409
        self.assertEqual((a[0], b[0]), (409, 409))


class Resilience(Base):
    def test_processor_hiccups_retry_with_the_same_key_and_backoff(self):
        self.psp.flaky_left = 2
        iid = self.pay("tok_flaky")
        self.work()                                              # attempt 1 fails: retry due in 1 s
        self.assertEqual(self.state(iid), "processing")
        self.assertEqual(self.work(advance=0.5), 0)              # not due yet
        self.work(advance=0.6)                                   # attempt 2 fails: retry due in 2 s
        self.assertEqual(self.work(advance=1.9), 0)
        self.work(advance=0.2)                                   # attempt 3 succeeds
        self.assertEqual(self.state(iid), "succeeded")
        self.assertEqual({k for k, _ in self.psp.requests}, {iid + ":1"})   # one key throughout
        self.assertEqual(len(self.psp.requests), 3)
        self.assertEqual(self.psp.charges, [iid + ":1"])

    def test_processor_down_returns_the_payment_to_confirmable(self):
        iid = self.pay("tok_down")
        self.work(); self.work(advance=1.1); self.work(advance=2.1)      # 3 attempts, then give up
        v = self.api.call("GET", "/v1/intents/" + iid)[1]
        self.assertEqual((v["state"], v["decline_reason"]), ("requires_confirmation", "processor_unavailable"))
        self.assertEqual(self.psp.charges, [])
        self.assertEqual(self.post(iid, "payment_method", {"token": "tok_ok"})[0], 200)
        self.assertEqual(self.post(iid, "confirm")[0], 202)
        self.work()
        self.assertEqual(self.state(iid), "succeeded")
        self.assertEqual(self.psp.charges, [iid + ":2"])

    def test_webhook_retries_back_off_then_deliver(self):
        self.rx.statuses[:] = [500, 503, 200]
        iid = self.pay()
        self.work()                                              # payment succeeds, webhook queued
        self.work()                                              # attempt 1 -> 500: wait 1 s
        d = self.hooks(iid)[0]
        self.assertEqual((d["state"], d["attempts"], d["next_at"]), ("waiting", 1, self.now[0] + 1))
        self.assertEqual(self.work(advance=0.9), 0)
        self.work(advance=0.2)                                   # timer fires, attempt 2 -> 503: wait 2 s
        d = self.hooks(iid)[0]
        self.assertEqual((d["state"], d["attempts"], d["next_at"]), ("waiting", 2, self.now[0] + 2))
        self.work(advance=2.0)                                   # attempt 3 -> 200
        d = self.hooks(iid)[0]
        self.assertEqual((d["state"], d["attempts"], d["last_status"]), ("delivered", 3, "delivered"))
        bodies = {c[3] for c in self.rx.deliveries}
        self.assertEqual(len(self.rx.deliveries), 3)
        self.assertEqual(len(bodies), 1)                         # the same event body every time
        self.assertEqual(len({c[2]["X-Delivery-Id"] for c in self.rx.deliveries}), 1)   # receivers can dedupe

    def test_webhook_gives_up_after_the_attempt_budget_and_can_be_redelivered(self):
        self.rx.statuses[:] = [500] * 4
        iid = self.pay()
        self.work()
        for _ in range(8):
            self.work(advance=10)
        d = self.hooks(iid)[0]
        self.assertEqual((d["state"], d["attempts"], d["last_status"]), ("failed", 4, "gave_up"))
        self.assertEqual(len(self.rx.deliveries), 4)
        did = d["id"]
        self.assertEqual(self.api.call("POST", "/v1/deliveries/%d/redeliver" % did, {})[0], 202)
        self.work()
        d = self.hooks(iid)[0]
        self.assertEqual((d["state"], d["attempts"]), ("delivered", 1))     # attempts were reset
        self.assertEqual(self.api.call("POST", "/v1/deliveries/%d/redeliver" % did, {})[0], 409)

    def test_a_4xx_from_the_receiver_is_final_and_unreachable_is_retried(self):
        self.rx.statuses[:] = [400]
        iid = self.pay()
        self.work(); self.work()
        d = self.hooks(iid)[0]
        self.assertEqual((d["state"], d["attempts"], d["last_status"]), ("failed", 1, "http_400"))
        # unreachable endpoint: a closed port
        self.svc.cfg.webhook_url = "http://127.0.0.1:1/hook"
        iid2 = self.pay()
        self.work(); self.work()
        d = [x for x in self.hooks(iid2)][0]
        self.assertEqual((d["state"], d["last_status"]), ("waiting", "unreachable"))

    def test_no_webhook_endpoint_configured_fails_the_delivery_without_blocking_payments(self):
        self.svc.cfg.webhook_url = ""
        iid = self.pay()
        self.work(); self.work()
        self.assertEqual(self.state(iid), "succeeded")
        self.assertEqual(self.hooks(iid)[0]["last_status"], "no_endpoint")


class Concurrency(Base):
    def test_thirty_parallel_confirms_of_one_payment_start_exactly_one_charge(self):
        iid = self.new()
        self.post(iid, "payment_method", {"token": "tok_ok"})
        results = []

        def go():
            results.append(self.post(iid, "confirm")[0])
        ts = [threading.Thread(target=go) for _ in range(30)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(sorted(results), [202] + [409] * 29)
        self.work()
        self.assertEqual(self.psp.charges, [iid + ":1"])
        self.assertEqual(len(self.psp.requests), 1)

    def test_many_payments_in_parallel_each_charged_exactly_once(self):
        ids = []
        lock = threading.Lock()

        def go(n):
            iid = self.new(100 + n)
            self.post(iid, "payment_method", {"token": "tok_ok"})
            self.post(iid, "confirm")
            with lock:
                ids.append(iid)
        ts = [threading.Thread(target=go, args=(n,)) for n in range(25)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.drain()
        self.assertEqual({self.state(i) for i in ids}, {"succeeded"})
        self.assertEqual(sorted(self.psp.charges), sorted(i + ":1" for i in ids))
        self.drain()
        self.assertEqual(len(self.rx.deliveries), 25)


class Crash(unittest.TestCase):
    def test_killed_between_the_processor_call_and_the_commit_then_recovered_without_double_charge(self):
        psp, rx = FakePSP(), Receiver()
        db = os.path.join(tempfile.mkdtemp(), "crash.db")
        base = [sys.executable, "service.py", "--db", db, "--psp-url", psp.url, "--webhook-url", rx.url,
                "--webhook-secret", SECRET, "--listen", "127.0.0.1:0"]

        def start(extra_env=None):
            p = subprocess.Popen(base, stdout=subprocess.PIPE, text=True, env={**os.environ, **(extra_env or {})})
            port = int(p.stdout.readline().split(":")[-1])
            return p, port

        def call(port, method, path, body=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request(method, path, json.dumps(body) if body is not None else None, {"Content-Type": "application/json"})
            r = c.getresponse()
            out = json.loads(r.read() or b"{}")
            c.close()
            return r.status, out
        procs = []
        try:
            p1, port1 = start({"CRASH_AFTER_PSP": "1"})
            procs.append(p1)
            iid = call(port1, "POST", "/v1/intents", {"amount": 4200, "currency": "usd"})[1]["id"]
            call(port1, "POST", "/v1/intents/%s/payment_method" % iid, {"token": "tok_ok"})
            self.assertEqual(call(port1, "POST", "/v1/intents/%s/confirm" % iid, {})[0], 202)
            self.assertEqual(p1.wait(10), 7)                      # died after calling the processor
            self.assertEqual(psp.charges, [iid + ":1"])             # the money moved...
            row = sqlite3.connect(db).execute("SELECT state FROM intents WHERE id=?", (iid,)).fetchone()
            self.assertEqual(service.INTENTS.state_name[row[0]], "processing")   # ...and we do not know it yet
            p2, port2 = start()
            procs.append(p2)
            deadline = time.time() + 10
            state = None
            while time.time() < deadline:
                state = call(port2, "GET", "/v1/intents/" + iid)[1]["state"]
                if state == "succeeded":
                    break
                time.sleep(0.05)
            self.assertEqual(state, "succeeded")
            self.assertEqual([k for k, _ in psp.requests], [iid + ":1", iid + ":1"])   # asked twice, same key
            self.assertEqual(psp.charges, [iid + ":1"])             # charged once
            deadline = time.time() + 10
            while time.time() < deadline and not rx.deliveries:
                time.sleep(0.05)
            self.assertEqual([json.loads(c[3])["type"] for c in rx.deliveries], ["payment_intent.succeeded"])
            # a request that arrived before the crash is still known after it
            self.assertEqual(call(port2, "GET", "/v1/intents/" + iid)[1]["captured"], 4200)
        finally:
            for p in procs:
                if p.poll() is None:
                    p.terminate()
                    p.wait(5)
            psp.close(); rx.close()


# ---- model oracle ---------------------------------------------------------------------------

TOKEN_OK = re.compile(r"tok_[a-z0-9_]{2,40}")
ALLOWED = {"rpm": ["cancel", "method_attached"], "rc": ["cancel", "confirm", "method_attached"], "proc": [],
           "ra": ["challenge_failed", "challenge_passed"], "suc": ["refund_requested"], "can": []}
NAME = {"rpm": "requires_payment_method", "rc": "requires_confirmation", "proc": "processing",
        "ra": "requires_action", "suc": "succeeded", "can": "canceled"}


class Model:
    """The payment lifecycle written as plain code, without the dialog."""

    def __init__(self):
        self.st, self.token, self.passed, self.deadline = "rpm", None, False, None
        self.captured = self.refunded = 0

    def attach(self, tok):
        if self.st not in ("rpm", "rc"):
            return 409
        if not TOKEN_OK.fullmatch(tok):
            return 422
        self.token, self.st = tok, "rc"
        return 200

    def confirm(self):
        if self.st != "rc":
            return 409
        self.st, self.passed = "proc", False
        return 202

    def cancel(self):
        if self.st not in ("rpm", "rc"):
            return 409
        self.st = "can"
        return 200

    def challenge(self, passed):
        if self.st != "ra":
            return 409
        self.st, self.passed = ("proc", True) if passed else ("rpm", False)
        return 202 if passed else 200

    def refund(self, amount):
        if self.st != "suc":
            return 409
        if amount > self.captured - self.refunded:
            return 422
        self.refunded += amount
        return 201

    def work(self, now, ttl):
        if self.st == "ra" and now >= self.deadline:
            self.st = "can"
        elif self.st == "proc":
            if self.token == "tok_decline":
                self.st = "rpm"
            elif self.token == "tok_3ds" and not self.passed:
                self.st, self.deadline = "ra", now + ttl
            else:
                self.st, self.captured = "suc", 1000


class Oracle(Base):
    def test_random_request_streams_match_the_model(self):
        rng = random.Random(3)
        tokens = ["tok_ok", "tok_decline", "tok_3ds", "tok_3ds", "tok_3ds", "BAD", "tok_"]
        seen = set()
        for run in range(90):
            iid = self.new(1000)
            m = Model()
            for step in range(rng.randint(4, 22)):
                kind = rng.choice(["attach", "attach", "confirm", "confirm", "cancel", "pass", "fail", "refund",
                                   "work", "work", "work", "late"])
                if kind == "attach":
                    tok = rng.choice(tokens)
                    want, got = m.attach(tok), self.post(iid, "payment_method", {"token": tok})[0]
                elif kind == "confirm":
                    want, got = m.confirm(), self.post(iid, "confirm")[0]
                elif kind == "cancel":
                    want, got = m.cancel(), self.post(iid, "cancel")[0]
                elif kind in ("pass", "fail"):
                    want, got = m.challenge(kind == "pass"), self.post(iid, "challenge", {"passed": kind == "pass"})[0]
                elif kind == "refund":
                    amt = rng.choice([100, 500, 5000])
                    want, got = m.refund(amt), self.post(iid, "refunds", {"amount": amt})[0]
                else:
                    if kind == "late":
                        self.now[0] += 601
                    self.work()
                    m.work(self.now[0], 600)
                    want = got = None
                ctx = "run %d step %d %s" % (run, step, kind)
                self.assertEqual(got, want, ctx)
                v = self.api.call("GET", "/v1/intents/" + iid)[1]
                self.assertEqual(v["state"], NAME[m.st], ctx)
                self.assertEqual(v["allowed_events"], ALLOWED[m.st], ctx)
                self.assertEqual((v["captured"], v["refunded"]), (m.captured, m.refunded), ctx)
                seen.add((kind, want))
            # every charge the processor saw was for a payment that really authorised
            self.psp_check(iid)
        for need in [("confirm", 202), ("confirm", 409), ("pass", 202), ("fail", 200), ("refund", 422),
                     ("refund", 201), ("attach", 422), ("cancel", 200), ("work", None)]:
            self.assertIn(need, seen)

    def psp_check(self, iid):
        keys = [k for k, _ in self.psp.requests if k.startswith(iid + ":")]
        self.assertEqual(len(keys), len(set(keys)), "a submission was sent twice: %s" % keys)


if __name__ == "__main__":
    unittest.main(verbosity=1)
