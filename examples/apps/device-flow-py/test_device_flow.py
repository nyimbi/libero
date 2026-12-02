"""Runs the real client (dialog interpreter plus module code) against a scripted
authorization server on a real socket, and against an independent straight-line
RFC 8628 client, on fixed and random scenarios. No mocks: the server is a real
HTTP server, the clock is a recording sleep."""
import io
import json
import os
import random
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import device_flow as df


class Server:
    """device: 'ok' | 'http500' | 'incomplete'; polls: list of responses, each
    ('pending'|'slow_down'|'denied'|'expired'|'success'|'http500'|'garbage')."""

    def __init__(self, device="ok", polls=(), interval=3):
        self.device, self.polls, self.interval = device, list(polls), interval
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, body):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                form = self.rfile.read(n).decode()
                outer.requests.append((self.path, form))
                if self.path == "/device":
                    if outer.device == "http500":
                        return self.reply(500, {})
                    if outer.device == "incomplete":
                        return self.reply(200, {"user_code": "ABCD"})
                    return self.reply(200, {"device_code": "dev123", "user_code": "WDJB-MJHT",
                                            "verification_uri": "https://example.test/activate",
                                            "interval": outer.interval})
                kind = outer.polls.pop(0) if outer.polls else "pending"
                if kind == "success":
                    return self.reply(200, {"access_token": "at-1", "refresh_token": "rt-1"})
                if kind == "http500":
                    return self.reply(500, {})
                if kind == "garbage":
                    return self.reply(400, b"<html>not json")
                err = {"pending": "authorization_pending", "slow_down": "slow_down",
                       "denied": "access_denied", "expired": "expired_token"}[kind]
                return self.reply(400, {"error": err})

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.httpd.timeout = 0.01
        self.url = "http://127.0.0.1:%d" % self.httpd.server_port
        self.stop = False
        # handle_request in a loop, not serve_forever: shutdown() can deadlock
        # when called just as the serving thread starts.
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while not self.stop:
            self.httpd.handle_request()

    def close(self):
        self.stop = True
        self.thread.join()
        self.httpd.server_close()


def run_client(server, user_events, tmp):
    """Runs device_flow.main; returns (output lines, sleeps, tokens-or-None)."""
    sleeps, buf = [], io.StringIO()
    df.sleep = sleeps.append
    df.out = buf
    sys.stderr = io.StringIO()      # "ignored ..." notices
    path = os.path.join(tmp, "tokens.json")
    if os.path.exists(path):
        os.remove(path)
    try:
        df.main(["--base", server.url, "--tokens", path] + list(user_events))
    finally:
        sys.stderr = sys.__stderr__
    toks = None
    if os.path.exists(path):
        with open(path) as f:
            toks = json.load(f)
    return buf.getvalue().splitlines(), sleeps, toks


def oracle(server_cfg, user_events, tmp):
    """The same client as a plain loop. Talks to its own copy of the server."""
    srv = Server(**server_cfg)
    try:
        lines, sleeps, tokens = [], [], None
        post = lambda path, f: df.post.__wrapped__(srv.url, path, f) if hasattr(df.post, "__wrapped__") else _post(srv.url, path, f)
        status, body = post("/device", {"client_id": "demo-client"})
        if status != 200 or not all(k in body for k in ("device_code", "user_code", "verification_uri")):
            lines.append("error: device authorization failed (%s)" % (status or "no response"))
            return lines, sleeps, tokens, srv.requests
        interval = int(body.get("interval", 5))
        lines.append("Go to %s and enter %s" % (body["verification_uri"], body["user_code"]))
        events = list(user_events)
        while True:
            if events and events[0].lower() == "cancel":
                lines.append("cancelled")
                return lines, sleeps, tokens, srv.requests
            sleeps.append(interval)
            status, body = post("/token", {"grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                                           "device_code": body_dc(srv), "client_id": "demo-client"})
            if status == 200 and "access_token" in body:
                tokens = body
                lines.append("signed in")
                if events and events[0].lower() == "sign-out":
                    lines.append("signed out")
                    tokens = None
                return lines, sleeps, tokens, srv.requests
            err = body.get("error") if isinstance(body, dict) else None
            if status == 400 and err == "authorization_pending":
                continue
            if status == 400 and err == "slow_down":
                interval += 5
                continue
            if status == 400 and err == "access_denied":
                lines.append("denied: the user refused access")
            elif status == 400 and err == "expired_token":
                lines.append("expired: the code was not entered in time")
            else:
                lines.append("error: token endpoint failed (%s %s)" % (status or "no response", err or ""))
            return lines, sleeps, tokens, srv.requests
    finally:
        srv.close()


def body_dc(srv):
    return "dev123"


def _post(base, path, fields):
    # a second, independent POST helper (urllib via http.client)
    import http.client
    import urllib.parse
    u = urllib.parse.urlparse(base)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=5)
    c.request("POST", path, urllib.parse.urlencode(fields),
              {"Content-Type": "application/x-www-form-urlencoded"})
    r = c.getresponse()
    raw = r.read()
    c.close()
    try:
        return r.status, json.loads(raw or b"{}")
    except ValueError:
        return r.status, {}


class DeviceFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def go(self, user_events=(), **cfg):
        s = Server(**cfg)
        try:
            return run_client(s, user_events, self.tmp) + (s.requests,)
        finally:
            s.close()

    def test_happy_path_obeys_pending_and_slow_down(self):
        lines, sleeps, toks, reqs = self.go(polls=["pending", "slow_down", "pending", "success"])
        self.assertEqual(lines, ["Go to https://example.test/activate and enter WDJB-MJHT", "signed in"])
        self.assertEqual(sleeps, [3, 3, 8, 8])          # +5 after slow_down, per RFC 8628
        self.assertEqual(toks, {"access_token": "at-1", "refresh_token": "rt-1"})
        self.assertEqual(oct(os.stat(os.path.join(self.tmp, "tokens.json")).st_mode & 0o777), "0o600")
        self.assertEqual(len([r for r in reqs if r[0] == "/token"]), 4)
        self.assertIn("device_code=dev123", reqs[1][1])

    def test_denied_expired_and_server_errors(self):
        self.assertEqual(self.go(polls=["denied"])[0][-1], "denied: the user refused access")
        self.assertEqual(self.go(polls=["expired"])[0][-1], "expired: the code was not entered in time")
        self.assertIn("token endpoint failed (500", self.go(polls=["http500"])[0][-1])
        self.assertIn("token endpoint failed (400", self.go(polls=["garbage"])[0][-1])
        self.assertEqual(self.go(device="http500")[0], ["error: device authorization failed (500)"])
        self.assertEqual(self.go(device="incomplete")[0], ["error: device authorization failed (200)"])

    def test_cancel_while_waiting_never_polls(self):
        lines, sleeps, toks, reqs = self.go(["Cancel"], polls=["success"])
        self.assertEqual(lines[-1], "cancelled")
        self.assertEqual((sleeps, toks, [r[0] for r in reqs]), ([], None, ["/device"]))

    def test_sign_out_removes_the_token_file(self):
        lines, _, toks, _ = self.go(["Sign-Out"], polls=["success"])
        self.assertEqual(lines[-2:], ["signed in", "signed out"])
        self.assertIsNone(toks)

    def test_unreachable_server(self):
        s = Server()
        url = s.url
        s.close()
        class Dead: pass
        d = Dead(); d.url = url
        lines, _, _ = run_client(d, [], self.tmp)
        self.assertEqual(lines, ["error: device authorization failed (no response)"])

    def test_agrees_with_an_independent_client_on_random_scenarios(self):
        rng = random.Random(11)
        kinds = ["pending", "pending", "slow_down", "denied", "expired", "success", "http500", "garbage"]
        seen = set()
        for i in range(120):
            cfg = {"device": rng.choice(["ok"] * 8 + ["http500", "incomplete"]),
                   # always end on an outcome that stops the flow, or both clients poll forever
                   "polls": [rng.choice(kinds) for _ in range(rng.randint(0, 6))]
                            + [rng.choice(["denied", "expired", "success", "http500", "garbage"])],
                   "interval": rng.randint(1, 9)}
            ue = rng.choice([[], [], [], ["Cancel"], ["Sign-Out"]])
            s = Server(**cfg)
            try:
                got = run_client(s, ue, self.tmp)
                reqs = s.requests
            finally:
                s.close()
            want = oracle(cfg, ue, self.tmp)
            ctx = "scenario %d %r events %r" % (i, cfg, ue)
            self.assertEqual(got[0], want[0], ctx)
            self.assertEqual(got[1], want[1], ctx)
            self.assertEqual(got[2], want[2], ctx)
            self.assertEqual(reqs, want[3], ctx)
            seen.add(got[0][-1].split(":")[0] if got[0] else "")
        self.assertTrue({"signed in", "denied", "expired", "error", "cancelled"} <= seen, seen)


if __name__ == "__main__":
    unittest.main(verbosity=1)
