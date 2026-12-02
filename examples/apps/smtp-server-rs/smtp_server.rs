// mailin: an inbound SMTP server (RFC 5321) with Maildir delivery.
//
//   mailin [--listen ADDR] [--spool DIR] [--hostname NAME] [--domain D]...
//          [--max-size BYTES] [--max-rcpts N] [--user NAME:PASS]...
//          [--require-auth] [--idle-secs N] [--max-conns N]
//
// One thread and one dialog instance per connection. The dialog in
// smtp_server.l enforces the protocol's command sequencing; the functions
// below parse arguments, apply policy and write the mail.
//
// Accepts mail for the --domain names (anything, once authenticated), stores
// each message once per recipient in SPOOL/domain/local/new/, and supports
// EHLO extensions SIZE, 8BITMIME, ENHANCEDSTATUSCODES and AUTH PLAIN. No TLS:
// run it behind a TLS terminator or on a trusted network.

#![allow(unused, non_snake_case)]

mod smtp_server_fsm;
use smtp_server_fsm as lr;

use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering};
use std::sync::Arc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

pub struct Config {
    hostname: String,
    domains: Vec<String>,
    max_size: usize,
    max_rcpts: usize,
    spool: PathBuf,
    users: Vec<(String, String)>,
    require_auth: bool,
    idle: Duration,
    max_conns: usize,
}

/// One connection's data; modules reach it as `lr.ctx`.
pub struct Ctx {
    cfg: Arc<Config>,
    reader: BufReader<TcpStream>,
    writer: TcpStream,
    peer: String,
    verb: String,            // the command being handled, upper case
    arg: String,             // the rest of its line
    client: String,          // name given in HELO/EHLO
    extended: bool,          // client used EHLO
    authed: Option<String>,
    raw_mode: bool,          // next line is an AUTH response, not a command
    from: Option<String>,
    declared_size: usize,
    rcpts: Vec<(String, String)>, // (local part, domain), lower case
    data: Vec<u8>,
    too_big: bool,
}

static MSG_COUNTER: AtomicU64 = AtomicU64::new(0);
static ACTIVE: AtomicUsize = AtomicUsize::new(0);

fn main() {
    let mut listen = "127.0.0.1:2525".to_string();
    let mut cfg = Config {
        hostname: "localhost".into(), domains: vec![], max_size: 10 * 1024 * 1024, max_rcpts: 100,
        spool: PathBuf::from("spool"), users: vec![], require_auth: false,
        idle: Duration::from_secs(300), max_conns: 1000,
    };
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut i = 0;
    let need = |i: usize| -> String {
        args.get(i + 1).cloned().unwrap_or_else(|| { eprintln!("mailin: {} needs a value", args[i]); std::process::exit(2) })
    };
    let num = |s: String, what: &str| -> u64 {
        s.parse().unwrap_or_else(|_| { eprintln!("mailin: {} must be a number", what); std::process::exit(2) })
    };
    while i < args.len() {
        match args[i].as_str() {
            "--listen" => { listen = need(i); i += 1 }
            "--spool" => { cfg.spool = PathBuf::from(need(i)); i += 1 }
            "--hostname" => { cfg.hostname = need(i); i += 1 }
            "--domain" => { cfg.domains.push(need(i).to_ascii_lowercase()); i += 1 }
            "--max-size" => { cfg.max_size = num(need(i), "--max-size") as usize; i += 1 }
            "--max-rcpts" => { cfg.max_rcpts = num(need(i), "--max-rcpts") as usize; i += 1 }
            "--idle-secs" => { cfg.idle = Duration::from_millis(num(need(i), "--idle-secs") * 1000); i += 1 }
            "--idle-ms" => { cfg.idle = Duration::from_millis(num(need(i), "--idle-ms")); i += 1 }
            "--max-conns" => { cfg.max_conns = num(need(i), "--max-conns") as usize; i += 1 }
            "--require-auth" => cfg.require_auth = true,
            "--user" => {
                let u = need(i); i += 1;
                match u.split_once(':') {
                    Some((n, p)) => cfg.users.push((n.to_string(), p.to_string())),
                    None => { eprintln!("mailin: --user wants NAME:PASS"); std::process::exit(2) }
                }
            }
            other => { eprintln!("mailin: unknown option {}", other); std::process::exit(2) }
        }
        i += 1;
    }
    let listener = TcpListener::bind(&listen).unwrap_or_else(|e| { eprintln!("mailin: {}: {}", listen, e); std::process::exit(1) });
    println!("listening {}", listener.local_addr().unwrap());
    std::io::stdout().flush().ok();
    let cfg = Arc::new(cfg);
    for conn in listener.incoming() {
        let Ok(stream) = conn else { continue };
        if ACTIVE.fetch_add(1, Ordering::SeqCst) >= cfg.max_conns {
            ACTIVE.fetch_sub(1, Ordering::SeqCst);
            let mut s = stream;
            let _ = s.write_all(b"421 4.3.2 Too many connections\r\n");
            continue;
        }
        let cfg = Arc::clone(&cfg);
        std::thread::spawn(move || {
            serve(stream, cfg);
            ACTIVE.fetch_sub(1, Ordering::SeqCst);
        });
    }
}

/// Runs one connection to completion with its own dialog instance.
fn serve(stream: TcpStream, cfg: Arc<Config>) {
    let _ = stream.set_read_timeout(Some(cfg.idle));
    let _ = stream.set_nodelay(true);
    let peer = stream.peer_addr().map(|a| a.to_string()).unwrap_or_default();
    let Ok(writer) = stream.try_clone() else { return };
    let ctx = Ctx {
        cfg, reader: BufReader::new(stream), writer, peer, verb: String::new(), arg: String::new(),
        client: String::new(), extended: false, authed: None, raw_mode: false, from: None,
        declared_size: 0, rcpts: vec![], data: vec![], too_big: false,
    };
    let mut fsm = lr::Fsm::new(ctx);
    lr::run(&mut fsm);
}

fn say(c: &mut Ctx, line: &str) {
    let _ = c.writer.write_all(format!("{}\r\n", line).as_bytes());
}

enum Got { Line(Vec<u8>, bool), Eof, Timeout }

/// Reads one line without its CR LF, keeping at most `max` bytes; the flag
/// says the line was longer. A slow or silent peer shows up as Timeout.
fn read_limited<R: BufRead>(r: &mut R, max: usize) -> Got {
    let mut out = Vec::new();
    let mut over = false;
    loop {
        let (found, chunk) = match r.fill_buf() {
            Ok(b) if b.is_empty() => return Got::Eof,
            Ok(b) => {
                let p = b.iter().position(|&x| x == b'\n');
                (p, b[..p.unwrap_or(b.len())].to_vec())
            }
            Err(e) => match e.kind() {
                std::io::ErrorKind::Interrupted => continue,
                std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut => return Got::Timeout,
                _ => return Got::Eof,
            },
        };
        let used = found.map_or(chunk.len(), |p| p + 1);
        if out.len() + chunk.len() > max { over = true } else { out.extend_from_slice(&chunk) }
        r.consume(used);
        if found.is_some() {
            if out.last() == Some(&b'\r') { out.pop(); }
            return Got::Line(out, over);
        }
    }
}

/// An address inside <...>: at most one @, both parts present, no controls.
fn parse_path(s: &str) -> Option<(String, &str)> {
    let s = s.trim_start();
    let rest = s.strip_prefix('<')?;
    let end = rest.find('>')?;
    let addr = &rest[..end];
    if addr.len() > 254 || addr.chars().any(|c| c.is_control() || c == ' ' || c == '<' || c == '"') { return None; }
    if let Some((l, d)) = addr.split_once('@') {
        if l.is_empty() || d.is_empty() || d.contains('@') || l.len() > 64 { return None; }
    }
    Some((addr.to_string(), &rest[end + 1..]))
}

fn mailbox_safe(local: &str) -> bool {
    !local.is_empty() && !local.starts_with('.') && !local.contains("..")
        && local.bytes().all(|b| b.is_ascii_alphanumeric() || b"._+-".contains(&b))
}

fn b64_decode(s: &str) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let (mut acc, mut bits) = (0u32, 0);
    for ch in s.trim().bytes() {
        let v = match ch {
            b'A'..=b'Z' => ch - b'A', b'a'..=b'z' => ch - b'a' + 26, b'0'..=b'9' => ch - b'0' + 52,
            b'+' => 62, b'/' => 63, b'=' => break, _ => return None,
        } as u32;
        acc = (acc << 6) | v;
        bits += 6;
        if bits >= 8 { bits -= 8; out.push((acc >> bits) as u8); acc &= (1 << bits) - 1; }
    }
    Some(out)
}

fn rfc2822_now() -> String {
    let secs = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs() as i64;
    let (days, rem) = (secs.div_euclid(86400), secs.rem_euclid(86400));
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z.rem_euclid(146097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + if m <= 2 { 1 } else { 0 };
    let wd = ["Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"][days.rem_euclid(7) as usize];
    let mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][(m - 1) as usize];
    format!("{}, {:02} {} {} {:02}:{:02}:{:02} +0000", wd, d, mon, y, rem / 3600, rem % 3600 / 60, rem % 60)
}

fn verify_plain(c: &mut Ctx, b64: &str) {
    let ok = b64_decode(b64).and_then(|raw| {
        let parts: Vec<&[u8]> = raw.split(|&b| b == 0).collect();
        if parts.len() != 3 { return None; }
        let (u, p) = (String::from_utf8_lossy(parts[1]).to_string(), String::from_utf8_lossy(parts[2]).to_string());
        c.cfg.users.iter().find(|(n, w)| *n == u && w.len() == p.len()
            && w.bytes().zip(p.bytes()).fold(0u8, |a, (x, y)| a | (x ^ y)) == 0).map(|_| u)
    });
    match ok {
        Some(u) => { c.authed = Some(u); say(c, "235 2.7.0 Authentication successful") }
        None => say(c, "535 5.7.8 Authentication credentials invalid"),
    }
}

//////////////////////////   INITIALISE THE PROGRAM   //////////////////////////

fn initialise_the_program(lr: &mut lr::Fsm) {
    lr.the_next_event = lr::ok_event;
}

///////////////////////////   GET EXTERNAL EVENT   ////////////////////////////

/// Turns what the client sent into a dialog event.
fn get_external_event(lr: &mut lr::Fsm) {
    let max = if lr.ctx.raw_mode { 12288 } else { 2048 };
    let got = read_limited(&mut lr.ctx.reader, max);
    let (line, over) = match got {
        Got::Eof => { lr.the_next_event = lr::disconnect_event; return }
        Got::Timeout => { lr.the_next_event = lr::timeout_event; return }
        Got::Line(l, o) => (String::from_utf8_lossy(&l).to_string(), o),
    };
    if lr.ctx.raw_mode {
        lr.ctx.raw_mode = false;
        lr.ctx.arg = line;
        lr.the_next_event = lr::auth_response_event;
        return;
    }
    let (verb, arg) = match line.trim_start().split_once(' ') {
        Some((v, a)) => (v.to_ascii_uppercase(), a.trim().to_string()),
        None => (line.trim().to_ascii_uppercase(), String::new()),
    };
    lr.ctx.verb = verb.clone();
    lr.ctx.arg = arg;
    lr.the_next_event = if over { lr::unknown_event } else { match verb.as_str() {
        "HELO" => lr::helo_event, "EHLO" => lr::ehlo_event, "MAIL" => lr::mail_event,
        "RCPT" => lr::rcpt_event, "DATA" => lr::data_event, "RSET" => lr::rset_event,
        "NOOP" => lr::noop_event, "QUIT" => lr::quit_event, "VRFY" => lr::vrfy_event,
        "AUTH" => lr::auth_event,
        "EXPN" | "HELP" | "STARTTLS" | "TURN" | "SEND" | "SOML" | "SAML" => lr::unimplemented_event,
        _ => lr::unknown_event,
    } };
}

//////////////////////////   TERMINATE THE PROGRAM   ///////////////////////////

fn terminate_the_program(lr: &mut lr::Fsm) {
    let _ = lr.ctx.writer.shutdown(std::net::Shutdown::Both);
    lr.the_next_event = lr::terminate_event;
}

//////////////////////////////   CHECK GREETING   /////////////////////////////

fn check_greeting(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    if c.arg.is_empty() || c.arg.len() > 255 || c.arg.chars().any(|ch| ch.is_control()) {
        say(c, &format!("501 5.5.4 Syntax: {} hostname", c.verb));
        lr.the_next_event = lr::greeting_rejected_event;
        return;
    }
    c.client = c.arg.clone();
    c.extended = c.verb == "EHLO";
    lr.the_next_event = lr::greeting_accepted_event;
}

//////////////////////////////   SEND GREETING   //////////////////////////////

fn send_greeting(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    if !c.extended {
        let h = c.cfg.hostname.clone();
        say(c, &format!("250 {}", h));
        return;
    }
    let mut lines = vec![format!("{} greets {}", c.cfg.hostname, c.client), format!("SIZE {}", c.cfg.max_size),
                         "8BITMIME".to_string()];
    if !c.cfg.users.is_empty() { lines.push("AUTH PLAIN".to_string()); }
    lines.push("ENHANCEDSTATUSCODES".to_string());
    let n = lines.len();
    for (i, l) in lines.iter().enumerate() {
        say(c, &format!("250{}{}", if i + 1 < n { "-" } else { " " }, l));
    }
}

///////////////////////////////   SEND BANNER   ///////////////////////////////

fn send_banner(lr: &mut lr::Fsm) {
    let h = lr.ctx.cfg.hostname.clone();
    say(&mut lr.ctx, &format!("220 {} ESMTP mailin ready", h));
}

////////////////////////////////   BEGIN AUTH   ///////////////////////////////

fn begin_auth(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    if c.cfg.users.is_empty() { return say(c, "502 5.5.1 Authentication not supported"); }
    if c.authed.is_some() { return say(c, "503 5.5.1 Already authenticated"); }
    let mut it = c.arg.split_whitespace();
    let mech = it.next().unwrap_or("").to_ascii_uppercase();
    let initial = it.next().map(|s| s.to_string());
    if mech != "PLAIN" { return say(c, "504 5.5.4 Unrecognized authentication type"); }
    match initial {
        Some(ir) if ir == "=" => verify_plain(c, ""),
        Some(ir) => verify_plain(c, &ir),
        None => {
            say(c, "334 ");
            c.raw_mode = true;
            lr.the_next_event = lr::auth_continue_event;
        }
    }
}

///////////////////////////////   FINISH AUTH   ///////////////////////////////

fn finish_auth(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    let line = c.arg.trim().to_string();
    if line == "*" { return say(c, "501 5.0.0 Authentication cancelled"); }
    verify_plain(c, &line);
}

///////////////////////////////   CHECK SENDER   //////////////////////////////

fn check_sender(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    let reject = |c: &mut Ctx, text: &str| {
        say(c, text);
    };
    if c.cfg.require_auth && c.authed.is_none() {
        say(c, "530 5.7.0 Authentication required");
        lr.the_next_event = lr::sender_rejected_event;
        return;
    }
    let up = c.arg.to_ascii_uppercase();
    let verdict: Result<(String, usize), &str> = (|| {
        if !up.starts_with("FROM:") { return Err("501 5.5.4 Syntax: MAIL FROM:<address> [SIZE=n]"); }
        let (addr, rest) = parse_path(&c.arg[5..]).ok_or("501 5.1.7 Bad sender address syntax")?;
        if !addr.is_empty() && !addr.contains('@') { return Err("501 5.1.7 Bad sender address syntax"); }
        let mut size = 0usize;
        for p in rest.split_whitespace() {
            let pu = p.to_ascii_uppercase();
            if let Some(n) = pu.strip_prefix("SIZE=") {
                size = n.parse().map_err(|_| "501 5.5.4 Bad SIZE value")?;
            } else if pu != "BODY=7BIT" && pu != "BODY=8BITMIME" {
                return Err("555 5.5.4 MAIL FROM parameter not recognized");
            }
        }
        if size > c.cfg.max_size { return Err("552 5.3.4 Message size exceeds fixed limit"); }
        Ok((addr, size))
    })();
    match verdict {
        Ok((addr, size)) => {
            c.from = Some(addr);
            c.declared_size = size;
            say(c, "250 2.1.0 Sender OK");
            lr.the_next_event = lr::sender_accepted_event;
        }
        Err(text) => {
            say(c, text);
            lr.the_next_event = lr::sender_rejected_event;
        }
    }
}

/////////////////////////////   CHECK RECIPIENT   /////////////////////////////

fn check_recipient(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    let up = c.arg.to_ascii_uppercase();
    let verdict: Result<(String, String), &str> = (|| {
        if !up.starts_with("TO:") { return Err("501 5.5.4 Syntax: RCPT TO:<address>"); }
        let (addr, rest) = parse_path(&c.arg[3..]).ok_or("501 5.1.3 Bad recipient address syntax")?;
        if !rest.trim().is_empty() { return Err("555 5.5.4 RCPT TO parameter not recognized"); }
        // RFC 5321 section 4.5.1: <postmaster> without a domain must be accepted
        let (local, domain) = match addr.split_once('@') {
            Some(p) => p,
            None if addr.eq_ignore_ascii_case("postmaster") => {
                ("postmaster", c.cfg.domains.first().map(|d| d.as_str()).unwrap_or(&c.cfg.hostname))
            }
            None => return Err("501 5.1.3 Bad recipient address syntax"),
        };
        let domain = domain.to_ascii_lowercase();
        if c.authed.is_none() && !c.cfg.domains.contains(&domain) {
            return Err("554 5.7.1 Relay access denied");
        }
        if !mailbox_safe(&local.to_ascii_lowercase()) { return Err("553 5.1.3 Mailbox name not allowed"); }
        if c.rcpts.len() >= c.cfg.max_rcpts { return Err("452 4.5.3 Too many recipients"); }
        Ok((local.to_ascii_lowercase(), domain))
    })();
    match verdict {
        Ok(r) => {
            if !c.rcpts.contains(&r) { c.rcpts.push(r); }
            say(c, "250 2.1.5 Recipient OK");
            lr.the_next_event = lr::recipient_accepted_event;
        }
        Err(text) => {
            say(c, text);
            lr.the_next_event = lr::recipient_rejected_event;
        }
    }
}

////////////////////////////////   START DATA   ///////////////////////////////

fn start_data(lr: &mut lr::Fsm) {
    lr.ctx.data.clear();
    lr.ctx.too_big = false;
    say(&mut lr.ctx, "354 End data with <CR><LF>.<CR><LF>");
}

///////////////////////////////   READ MESSAGE   //////////////////////////////

/// Reads lines up to the lone dot. Past the size limit it keeps reading (so the
/// client stays in step) but stops storing.
fn read_message(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    loop {
        match read_limited(&mut c.reader, 65536) {
            Got::Eof => { lr.the_next_event = lr::disconnect_event; return }
            Got::Timeout => { lr.the_next_event = lr::timeout_event; return }
            Got::Line(l, over) => {
                if l == b"." && !over { break; }
                let body: &[u8] = if l.first() == Some(&b'.') { &l[1..] } else { &l };
                if over || c.data.len() + body.len() + 2 > c.cfg.max_size { c.too_big = true; }
                if !c.too_big {
                    c.data.extend_from_slice(body);
                    c.data.extend_from_slice(b"\r\n");
                }
            }
        }
    }
    lr.the_next_event = if c.too_big { lr::message_too_big_event } else { lr::message_complete_event };
}

/////////////////////////////   DELIVER MESSAGE   /////////////////////////////

fn deliver_message(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    let id = format!("{:x}{:04x}", SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos(),
                     MSG_COUNTER.fetch_add(1, Ordering::SeqCst));
    let header = format!("Return-Path: <{}>\r\nReceived: from {} ({}) by {} with {}{}; {}\r\n",
        c.from.clone().unwrap_or_default(), c.client, c.peer, c.cfg.hostname,
        if c.extended { "ESMTP" } else { "SMTP" }, if c.authed.is_some() { "A" } else { "" }, rfc2822_now());
    let mut body = header.into_bytes();
    body.extend_from_slice(&c.data);
    let result = (|| -> std::io::Result<()> {
        for (local, domain) in &c.rcpts {
            let boxdir = c.cfg.spool.join(domain).join(local);
            fs::create_dir_all(boxdir.join("tmp"))?;
            fs::create_dir_all(boxdir.join("new"))?;
            let tmp = boxdir.join("tmp").join(&id);
            let mut f = fs::File::create(&tmp)?;
            f.write_all(&body)?;
            f.sync_all()?;
            fs::rename(&tmp, boxdir.join("new").join(&id))?;
        }
        Ok(())
    })();
    match result {
        Ok(()) => say(c, &format!("250 2.0.0 OK queued as {}", id)),
        Err(_) => say(c, "451 4.3.0 Local error in processing, try again later"),
    }
}

////////////////////////////   RESET TRANSACTION   ////////////////////////////

fn reset_transaction(lr: &mut lr::Fsm) {
    let c = &mut lr.ctx;
    c.from = None;
    c.declared_size = 0;
    c.rcpts.clear();
    c.data.clear();
    c.too_big = false;
}

/////////////////////////////////   REPLY OK   ////////////////////////////////

fn reply_ok(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "250 2.0.0 OK");
}

////////////////////////////////   REPLY BYE   ////////////////////////////////

fn reply_bye(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "221 2.0.0 Bye");
}

///////////////////////////   REPLY CANNOT VERIFY   ///////////////////////////

fn reply_cannot_verify(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "252 2.5.2 Cannot VRFY user, but will accept message and attempt delivery");
}

//////////////////////////   REPLY NOT IMPLEMENTED   //////////////////////////

fn reply_not_implemented(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "502 5.5.1 Command not implemented");
}

//////////////////////////////   REPLY UNKNOWN   //////////////////////////////

fn reply_unknown(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "500 5.5.2 Syntax error, command unrecognized");
}

////////////////////////////   REPLY BAD SEQUENCE   ///////////////////////////

fn reply_bad_sequence(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "503 5.5.1 Bad sequence of commands");
}

///////////////////////////   REPLY NEED RECIPIENT   //////////////////////////

fn reply_need_recipient(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "503 5.5.1 Need RCPT before DATA");
}

//////////////////////////////   REPLY TIMEOUT   //////////////////////////////

fn reply_timeout(lr: &mut lr::Fsm) {
    let h = lr.ctx.cfg.hostname.clone();
    say(&mut lr.ctx, &format!("421 4.4.2 {} Idle timeout, closing connection", h));
}

//////////////////////////////   REPLY TOO BIG   //////////////////////////////

fn reply_too_big(lr: &mut lr::Fsm) {
    say(&mut lr.ctx, "552 5.3.4 Message size exceeds fixed limit");
}
