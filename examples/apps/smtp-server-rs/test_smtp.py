"""Tests for mailin. Real clients only: Python's smtplib (an independent SMTP
implementation) and raw sockets for the cases smtplib refuses to send. The
server is the compiled binary, started per test class on a free port.
Usage: python3 test_smtp.py ./mailin"""
import base64
import os
import random
import smtplib
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

BIN = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "./mailin"
sys.argv = sys.argv[:1] + [a for a in sys.argv[2:]]


class Server:
    def __init__(self, *opts):
        self.spool = tempfile.mkdtemp(prefix="mailin-")
        self.proc = subprocess.Popen(
            [BIN, "--listen", "127.0.0.1:0", "--spool", self.spool, "--hostname", "mx.test",
             "--domain", "example.test", *opts], stdout=subprocess.PIPE, text=True)
        line = self.proc.stdout.readline()
        assert line.startswith("listening "), line
        host, port = line.split()[1].rsplit(":", 1)
        self.host, self.port = host, int(port)

    def stop(self):
        self.proc.terminate()
        self.proc.wait(5)

    def mailbox(self, local, domain="example.test"):
        d = Path(self.spool) / domain / local / "new"
        return sorted(d.iterdir()) if d.exists() else []

    def all_files(self):
        return [p for p in Path(self.spool).rglob("*") if p.is_file()]


class Raw:
    """Line-level client."""

    def __init__(self, srv, timeout=5):
        self.s = socket.create_connection((srv.host, srv.port), timeout=timeout)
        self.f = self.s.makefile("rb")
        self.banner = self.reply()

    def reply(self):
        lines = []
        while True:
            raw = self.f.readline()
            if not raw:
                return lines or None
            t = raw.decode().rstrip("\r\n")
            lines.append(t)
            if len(t) < 4 or t[3] == " ":
                return lines

    def send(self, text):
        self.s.sendall(text.encode() if isinstance(text, str) else text)

    def cmd(self, text):
        self.send(text + "\r\n")
        return self.reply()

    def code(self, text):
        r = self.cmd(text)
        return int(r[-1][:3]) if r else None

    def closed(self):
        try:
            return self.s.recv(1) == b""
        except (socket.timeout, ConnectionError):
            return False

    def close(self):
        self.f.close()          # the file object holds the socket open otherwise
        self.s.close()


def norm(b):
    return b.replace(b"\r\n", b"\n")


def body_of(path):
    """The message as sent: everything after the two trace headers we add."""
    raw = Path(path).read_bytes()
    head, _, rest = raw.partition(b"\r\n")           # Return-Path
    assert head.startswith(b"Return-Path: <"), head
    _, _, rest = rest.partition(b"\r\n")             # Received
    return rest


class Basic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = Server("--max-size", "20000")

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()

    def conn(self):
        c = smtplib.SMTP(self.srv.host, self.srv.port, local_hostname="client.test", timeout=5)
        self.addCleanup(lambda: c.close())
        return c

    def test_delivers_one_copy_per_recipient_with_trace_headers(self):
        c = self.conn()
        msg = "From: a@sender.test\r\nTo: bob@example.test\r\nSubject: hi\r\n\r\nhello world\r\n"
        self.assertEqual(c.sendmail("a@sender.test", ["bob@example.test", "carol@example.test"], msg), {})
        c.quit()
        for who in ("bob", "carol"):
            files = self.srv.mailbox(who)
            self.assertEqual(len(files), 1, who)
            raw = files[0].read_bytes()
            self.assertTrue(raw.startswith(b"Return-Path: <a@sender.test>\r\nReceived: from client.test ("))
            self.assertIn(b"by mx.test with ESMTP;", raw)
            self.assertEqual(body_of(files[0]), msg.encode())

    def test_dot_stuffing_round_trips(self):
        c = self.conn()
        msg = "Subject: dots\r\n\r\n.starts with a dot\r\n..two\r\n.\r\nafter lone dot\r\n"
        # smtplib dot-stuffs on send; the server must undo it exactly
        c.sendmail("a@sender.test", ["dots@example.test"], msg)
        self.assertEqual(body_of(self.srv.mailbox("dots")[0]), msg.encode())

    def test_eight_bit_body_and_null_sender(self):
        c = self.conn()
        msg = "Subject: café\r\n\r\néè déjà vu\r\n".encode()
        c.ehlo()
        self.assertTrue(c.has_extn("8bitmime"))
        c.sendmail("", ["bytes@example.test"], msg, mail_options=["BODY=8BITMIME"])
        f = self.srv.mailbox("bytes")[0]
        self.assertTrue(f.read_bytes().startswith(b"Return-Path: <>\r\n"))
        self.assertEqual(body_of(f), msg)

    def test_extensions_advertised(self):
        c = self.conn()
        code, text = c.ehlo()
        self.assertEqual(code, 250)
        t = text.decode()
        self.assertIn("SIZE 20000", t)
        self.assertIn("ENHANCEDSTATUSCODES", t)
        self.assertNotIn("AUTH", t)      # no users configured

    def test_relay_denied_but_good_recipient_still_delivered(self):
        c = self.conn()
        refused = c.sendmail("a@sender.test", ["ok@example.test", "x@elsewhere.test"], "Subject: s\r\n\r\nb\r\n")
        self.assertEqual(list(refused), ["x@elsewhere.test"])
        self.assertEqual(refused["x@elsewhere.test"][0], 554)
        self.assertEqual(len(self.srv.mailbox("ok")), 1)
        self.assertEqual(self.srv.mailbox("x", "elsewhere.test"), [])

    def test_all_recipients_refused_raises_and_stores_nothing(self):
        c = self.conn()
        with self.assertRaises(smtplib.SMTPRecipientsRefused):
            c.sendmail("a@sender.test", ["y@elsewhere.test"], "x")
        self.assertEqual(self.srv.mailbox("y", "elsewhere.test"), [])

    def test_unsafe_mailbox_names_cannot_escape_the_spool(self):
        r = Raw(self.srv)
        r.cmd("EHLO t")
        r.cmd("MAIL FROM:<a@b.test>")
        for bad in ["../evil", "a/b", ".hidden", "a..b", "a b", "a\\b"]:
            code = r.code("RCPT TO:<%s@example.test>" % bad)
            self.assertIn(code, (501, 553), bad)
        self.assertEqual(r.code("RCPT TO:<fine.name+tag@example.test>"), 250)
        r.close()
        spool = Path(self.srv.spool).resolve()
        for p in Path(self.srv.spool).parent.glob("evil*"):
            self.fail("escaped: %s" % p)
        for p in self.srv.all_files():
            self.assertTrue(str(p.resolve()).startswith(str(spool)))

    def test_declared_size_over_limit_refused_at_mail(self):
        r = Raw(self.srv)
        r.cmd("EHLO t")
        self.assertEqual(r.code("MAIL FROM:<a@b.test> SIZE=999999"), 552)
        self.assertEqual(r.code("MAIL FROM:<a@b.test> SIZE=100"), 250)
        r.close()

    def test_oversize_body_refused_after_data_and_connection_stays_usable(self):
        r = Raw(self.srv)
        r.cmd("EHLO t")
        r.cmd("MAIL FROM:<a@b.test>")
        r.cmd("RCPT TO:<big@example.test>")
        self.assertEqual(r.code("DATA"), 354)
        r.send(("x" * 70 + "\r\n") * 400 + ".\r\n")           # 28 KB > 20000
        self.assertEqual(int(r.reply()[-1][:3]), 552)
        self.assertEqual(self.srv.mailbox("big"), [])
        # the same connection can send a fresh transaction
        self.assertEqual(r.code("MAIL FROM:<a@b.test>"), 250)
        r.cmd("RCPT TO:<second@example.test>")
        r.cmd("DATA")
        r.send("small\r\n.\r\n")
        self.assertEqual(int(r.reply()[-1][:3]), 250)
        self.assertEqual(len(self.srv.mailbox("second")), 1)
        # the refused message's recipient must not leak into the next transaction
        self.assertEqual(self.srv.mailbox("big"), [])
        r.close()

    def test_command_sequencing_errors(self):
        r = Raw(self.srv)
        self.assertTrue(r.banner[0].startswith("220 mx.test ESMTP"))
        self.assertEqual(r.code("MAIL FROM:<a@b.test>"), 503)      # before EHLO
        self.assertEqual(r.code("RCPT TO:<a@example.test>"), 503)
        self.assertEqual(r.code("DATA"), 503)
        self.assertEqual(r.code("EHLO"), 501)                      # empty name, still not greeted
        self.assertEqual(r.code("MAIL FROM:<a@b.test>"), 503)
        self.assertEqual(r.code("HELO client.test"), 250)
        self.assertEqual(r.code("RCPT TO:<a@example.test>"), 503)   # no MAIL yet
        self.assertEqual(r.code("DATA"), 503)
        self.assertEqual(r.code("MAIL FROM:<a@b.test>"), 250)
        self.assertEqual(r.code("MAIL FROM:<c@d.test>"), 503)       # nested
        self.assertEqual(r.code("DATA"), 503)                       # no recipients
        self.assertEqual(r.code("RCPT TO:<u@example.test>"), 250)
        self.assertEqual(r.code("RSET"), 250)
        self.assertEqual(r.code("DATA"), 503)                       # RSET dropped the transaction
        self.assertEqual(r.code("MAIL FROM:<a@b.test>"), 250)
        self.assertEqual(r.code("EHLO again"), 250)                 # EHLO resets mid-transaction
        self.assertEqual(r.code("RCPT TO:<u@example.test>"), 503)
        r.close()

    def test_misc_commands(self):
        r = Raw(self.srv)
        self.assertEqual(r.code("NOOP"), 250)
        self.assertEqual(r.code("VRFY someone"), 252)
        self.assertEqual(r.code("STARTTLS"), 502)
        self.assertEqual(r.code("EXPN list"), 502)
        self.assertEqual(r.code("FROB"), 500)
        self.assertEqual(r.code(""), 500)
        self.assertEqual(r.code("ehlo lower.case"), 250)           # verbs are case-insensitive
        self.assertEqual(r.code("mail from: <a@b.test> body=8bitmime"), 250)
        self.assertEqual(r.code("MAIL FROM:<a@b.test> FOO=1"), 503)   # nested: sequence beats syntax
        self.assertEqual(r.code("RSET"), 250)
        self.assertEqual(r.code("MAIL FROM:<a@b.test> FOO=1"), 555)
        self.assertEqual(r.code("MAIL FROM:nobrackets"), 501)
        self.assertEqual(r.code("MAIL FROM:<two@@b.test>"), 501)
        self.assertEqual(r.code("MAIL"), 501)
        self.assertEqual(r.code("MAIL FROM:<a@b.test> SIZE=abc"), 501)
        r.cmd("MAIL FROM:<a@b.test>")
        self.assertEqual(r.code("RCPT TO:<nobody>"), 501)
        self.assertEqual(r.code("RCPT TO:<Postmaster>"), 250)         # RFC 5321 4.5.1
        self.assertEqual(r.code("RCPT"), 501)
        self.assertEqual(r.code("QUIT"), 221)
        self.assertTrue(r.closed())
        r.close()

    def test_overlong_command_line_is_refused_not_fatal(self):
        r = Raw(self.srv)
        self.assertEqual(r.code("EHLO " + "a" * 5000), 500)
        self.assertEqual(r.code("NOOP"), 250)
        r.close()

    def test_abrupt_disconnect_mid_data_stores_nothing(self):
        r = Raw(self.srv)
        r.cmd("EHLO t")
        r.cmd("MAIL FROM:<a@b.test>")
        r.cmd("RCPT TO:<gone@example.test>")
        r.cmd("DATA")
        r.send("partial message with no end")
        r.close()
        time.sleep(0.3)
        self.assertEqual(self.srv.mailbox("gone"), [])
        # and the server is still healthy
        c = self.conn()
        self.assertEqual(c.noop()[0], 250)

    def test_forty_concurrent_senders_five_messages_each(self):
        errors = []

        def worker(n):
            try:
                c = smtplib.SMTP(self.srv.host, self.srv.port, local_hostname="c%d.test" % n, timeout=10)
                for k in range(5):
                    c.sendmail("s%d@sender.test" % n, ["load@example.test"],
                               "Subject: m\r\n\r\nworker %d message %d\r\n" % (n, k))
                c.quit()
            except Exception as e:                      # noqa: BLE001
                errors.append(repr(e))

        ts = [threading.Thread(target=worker, args=(n,)) for n in range(40)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors, [])
        files = self.srv.mailbox("load")
        self.assertEqual(len(files), 200)
        bodies = {body_of(f) for f in files}
        self.assertEqual(len(bodies), 200)               # none lost, none merged
        self.assertEqual(len({f.name for f in files}), 200)


class Auth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = Server("--user", "alice:s3cret", "--require-auth")

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()

    def test_mail_refused_until_authenticated_and_then_may_relay(self):
        c = smtplib.SMTP(self.srv.host, self.srv.port, local_hostname="c.test", timeout=5)
        c.ehlo()
        self.assertIn("PLAIN", c.esmtp_features["auth"])
        with self.assertRaises(smtplib.SMTPSenderRefused) as e:
            c.sendmail("a@b.test", ["u@example.test"], "x")
        self.assertEqual(e.exception.smtp_code, 530)
        with self.assertRaises(smtplib.SMTPAuthenticationError) as e:
            c.login("alice", "wrong")
        self.assertEqual(e.exception.smtp_code, 535)
        c.login("alice", "s3cret")
        c.sendmail("alice@example.test", ["far@elsewhere.test"], "Subject: out\r\n\r\nrelayed\r\n")
        f = self.srv.mailbox("far", "elsewhere.test")[0]
        self.assertIn(b"with ESMTPA;", f.read_bytes())       # authenticated session is marked
        c.close()

    def test_auth_plain_with_continuation_cancel_and_repeat(self):
        r = Raw(self.srv)
        r.cmd("EHLO t")
        self.assertEqual(r.code("AUTH PLAIN"), 334)
        self.assertEqual(r.code("*"), 501)                   # cancelled
        self.assertEqual(r.code("AUTH PLAIN"), 334)
        good = base64.b64encode(b"\0alice\0s3cret").decode()
        self.assertEqual(r.code(good), 235)
        self.assertEqual(r.code("AUTH PLAIN " + good), 503)  # already authenticated
        self.assertEqual(r.code("MAIL FROM:<a@example.test>"), 250)
        self.assertEqual(r.code("AUTH PLAIN " + good), 503)  # mid-transaction: bad sequence anyway
        r.close()

    def test_auth_edge_cases(self):
        r = Raw(self.srv)
        r.cmd("EHLO t")
        self.assertEqual(r.code("AUTH CRAM-MD5"), 504)
        self.assertEqual(r.code("AUTH PLAIN !!!notbase64"), 535)
        self.assertEqual(r.code("AUTH PLAIN " + base64.b64encode(b"alice\0s3cret").decode()), 535)  # 2 fields
        self.assertEqual(r.code("AUTH PLAIN " + base64.b64encode(b"\0alice\0s3cre").decode()), 535)
        self.assertEqual(r.code("AUTH PLAIN " + base64.b64encode(b"\0alice\0s3crets").decode()), 535)
        r.close()

    def test_auth_response_line_is_not_a_command(self):
        # after "334" the next line is credentials even if it looks like a command
        r = Raw(self.srv)
        r.cmd("EHLO t")
        self.assertEqual(r.code("AUTH PLAIN"), 334)
        self.assertEqual(r.code("QUIT"), 535)
        self.assertEqual(r.code("QUIT"), 221)
        r.close()


class Timeouts(unittest.TestCase):
    def test_idle_connection_gets_421_and_is_closed(self):
        srv = Server("--idle-ms", "400")
        try:
            r = Raw(srv)
            self.assertEqual(r.reply()[-1][:3], "421")
            self.assertTrue(r.closed())
        finally:
            srv.stop()

    def test_idle_during_data_also_times_out(self):
        srv = Server("--idle-ms", "400")
        try:
            r = Raw(srv)
            r.cmd("EHLO t"); r.cmd("MAIL FROM:<a@b.test>"); r.cmd("RCPT TO:<t@example.test>"); r.cmd("DATA")
            r.send("half a message\r\n")
            self.assertEqual(r.reply()[-1][:3], "421")
            self.assertEqual(srv.mailbox("t"), [])
        finally:
            srv.stop()

    def test_connection_limit(self):
        srv = Server("--max-conns", "2")
        try:
            a, b = Raw(srv), Raw(srv)
            s = socket.create_connection((srv.host, srv.port), timeout=5)
            self.assertTrue(s.recv(100).startswith(b"421 4.3.2"))
            s.close()
            a.close()
            time.sleep(0.3)
            c = Raw(srv)                                     # a slot was freed
            self.assertTrue(c.banner[0].startswith("220"))
            b.close(); c.close()
        finally:
            srv.stop()

    def test_recipient_limit(self):
        srv = Server("--max-rcpts", "3")
        try:
            r = Raw(srv)
            r.cmd("EHLO t"); r.cmd("MAIL FROM:<a@b.test>")
            codes = [r.code("RCPT TO:<u%d@example.test>" % i) for i in range(5)]
            self.assertEqual(codes, [250, 250, 250, 452, 452])
        finally:
            srv.stop()


# ---- model oracle ----------------------------------------------------------------

class Model:
    """What RFC 5321 says each command should return, written without the dialog."""

    def __init__(self):
        self.greeted = False
        self.reset()

    def reset(self):
        self.has_from = False
        self.rcpts = 0

    def expect(self, line):
        verb, _, arg = line.partition(" ")
        verb = verb.upper()
        if verb in ("EHLO", "HELO"):
            if not arg.strip():
                return 501
            self.greeted = True
            self.reset()
            return 250
        if verb == "NOOP":
            return 250
        if verb == "VRFY":
            return 252
        if verb == "RSET":
            self.reset()
            return 250
        if verb == "STARTTLS":
            return 502
        if verb == "QUIT":
            return 221
        if verb == "MAIL":
            if not self.greeted or self.has_from:
                return 503
            if not arg.upper().startswith("FROM:<") or arg.count("@") > 1 or ">" not in arg:
                return 501
            self.has_from = True
            return 250
        if verb == "RCPT":
            if not self.greeted or not self.has_from:
                return 503
            if not arg.upper().startswith("TO:<") or ">" not in arg:
                return 501
            addr = arg[4:arg.index(">")]
            if addr.lower() == "postmaster":
                self.rcpts += 1
                return 250
            if "@" not in addr:
                return 501
            if addr.split("@")[1].lower() != "example.test":
                return 554
            self.rcpts += 1
            return 250
        if verb == "DATA":
            if not self.greeted or not self.has_from or self.rcpts == 0:
                return 503
            self.reset()
            return 354
        return 500


class Oracle(unittest.TestCase):
    def test_random_command_streams_match_the_model(self):
        srv = Server()
        try:
            pool = ["EHLO a.test", "HELO b.test", "EHLO", "MAIL FROM:<s@x.test>", "MAIL FROM:<s@x.test>",
                    "MAIL FROM:bad", "RCPT TO:<u@example.test>", "RCPT TO:<u@example.test>", "RCPT TO:<v@other.test>",
                    "RCPT TO:<nobody>", "RCPT TO:u", "DATA", "DATA", "RSET", "NOOP", "VRFY who", "FROB", "STARTTLS",
                    "mail from:<s@x.test>", "rcpt to:<w@EXAMPLE.test>"]
            rng = random.Random(5)
            seen = set()
            for run in range(120):
                r = Raw(srv)
                m = Model()
                for step in range(rng.randint(3, 25)):
                    line = rng.choice(pool)
                    want = m.expect(line)
                    got = r.code(line)
                    self.assertEqual(got, want, "run %d step %d: %r" % (run, step, line))
                    seen.add((line.split(" ")[0].upper(), want))
                    if got == 354:
                        r.send("body\r\n.\r\n")
                        self.assertEqual(int(r.reply()[-1][:3]), 250)
                self.assertEqual(r.code("QUIT"), 221)
                r.close()
            for need in [("DATA", 354), ("DATA", 503), ("MAIL", 503), ("RCPT", 554), ("RCPT", 503), ("EHLO", 501)]:
                self.assertIn(need, seen)
        finally:
            srv.stop()


if __name__ == "__main__":
    unittest.main(verbosity=1)
