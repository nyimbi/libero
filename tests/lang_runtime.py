#!/usr/bin/env python3
"""Generate the turnstile dialog for a target language, build it and run it.

Usage: lang_runtime.py LR_BINARY LANG [LANG ...]     (LANG: go ts rs)

For each language: (1) generate with the schema, build the untouched
skeleton plus stubs; (2) replace the skeleton with a real implementation
of the turnstile modules, build, run on three inputs and compare the
counters it prints.  A language whose toolchain is missing is skipped.
"""
import os, shutil, subprocess, sys, tempfile

lr = os.path.abspath(sys.argv[1])
langs = sys.argv[2:]
here = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(here, "..", "src")
fail = 0

CASES = [("pccpp", "coins=2 violations=2 bad=0 tally=6"),
         ("cxcq", "coins=2 violations=0 bad=1 tally=3"),
         ("", "coins=0 violations=0 bad=0 tally=1")]

def check(name, ok, detail=""):
    global fail
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else ": " + detail[-400:]))
    fail |= not ok

def sh(cmd, cwd, timeout=300):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=timeout, text=True)

GO = r'''package main

import (
	"fmt"
	"os"
)

var input string
var pos, coins, viol, bad, tally int

func main() {
	if len(os.Args) > 1 {
		input = os.Args[1]
	}
	run()
}
func initialise_the_program() { the_next_event = ok_event }
func get_external_event()     { the_next_event = quit_event }
func terminate_the_program() {
	the_next_event = terminate_event
	fmt.Printf("coins=%d violations=%d bad=%d tally=%d\n", coins, viol, bad, tally)
}
func get_next_input() {
	if pos >= len(input) {
		the_next_event = quit_event
		return
	}
	c := input[pos]
	pos++
	switch c {
	case 'c':
		the_next_event = coin_event
	case 'p':
		the_next_event = push_event
	case 'q':
		the_next_event = quit_event
	default:
		raise_exception(error_event)
	}
}
func tally_input()      { tally++ }
func count_coin()       { coins++ }
func count_violation()  { viol++ }
func report_bad_input() { bad++ }
'''

TS = r'''import * as lr from "./turnstile_fsm";
declare const process: { argv: string[]; stdout: { write(s: string): void } };

let input = "", pos = 0, coins = 0, viol = 0, bad = 0, tally = 0;

export function main(): void {
  input = process.argv[2] ?? "";
  lr.run({
    initialise_the_program, get_external_event, terminate_the_program,
    get_next_input, tally_input, count_coin, count_violation, report_bad_input,
  });
}
function initialise_the_program(): void { lr.st.the_next_event = lr.ok_event; }
function get_external_event(): void { lr.st.the_next_event = lr.quit_event; }
function terminate_the_program(): void {
  lr.st.the_next_event = lr.terminate_event;
  process.stdout.write(`coins=${coins} violations=${viol} bad=${bad} tally=${tally}\n`);
}
function get_next_input(): void {
  if (pos >= input.length) { lr.st.the_next_event = lr.quit_event; return; }
  const c = input[pos++];
  if (c === "c") lr.st.the_next_event = lr.coin_event;
  else if (c === "p") lr.st.the_next_event = lr.push_event;
  else if (c === "q") lr.st.the_next_event = lr.quit_event;
  else lr.raise_exception(lr.error_event);
}
function tally_input(): void { tally++; }
function count_coin(): void { coins++; }
function count_violation(): void { viol++; }
function report_bad_input(): void { bad++; }
main();
'''

RS = r'''#![allow(non_snake_case, dead_code)]
mod turnstile_fsm;
use turnstile_fsm as lr;

#[derive(Default)]
pub struct Ctx { input: Vec<u8>, pos: usize, coins: u32, viol: u32, bad: u32, tally: u32 }

fn main() {
    let arg = std::env::args().nth(1).unwrap_or_default();
    let mut fsm = lr::Fsm::new(Ctx { input: arg.into_bytes(), ..Default::default() });
    lr::run(&mut fsm);
}
fn initialise_the_program(lr: &mut lr::Fsm) { lr.the_next_event = lr::ok_event; }
fn get_external_event(lr: &mut lr::Fsm) { lr.the_next_event = lr::quit_event; }
fn terminate_the_program(lr: &mut lr::Fsm) {
    lr.the_next_event = lr::terminate_event;
    let c = &lr.ctx;
    println!("coins={} violations={} bad={} tally={}", c.coins, c.viol, c.bad, c.tally);
}
fn get_next_input(lr: &mut lr::Fsm) {
    if lr.ctx.pos >= lr.ctx.input.len() { lr.the_next_event = lr::quit_event; return; }
    let c = lr.ctx.input[lr.ctx.pos];
    lr.ctx.pos += 1;
    match c {
        b'c' => lr.the_next_event = lr::coin_event,
        b'p' => lr.the_next_event = lr::push_event,
        b'q' => lr.the_next_event = lr::quit_event,
        _ => lr.raise_exception(lr::error_event),
    }
}
fn tally_input(lr: &mut lr::Fsm) { lr.ctx.tally += 1; }
fn count_coin(lr: &mut lr::Fsm) { lr.ctx.coins += 1; }
fn count_violation(lr: &mut lr::Fsm) { lr.ctx.viol += 1; }
fn report_bad_input(lr: &mut lr::Fsm) { lr.ctx.bad += 1; }
'''

# per language: schema, skeleton name, generated names, build argv (in work dir), run argv, impl text
SPEC = {
  "go": dict(tool="go", schema="lrschema.go", skel="turnstile.go", impl=GO,
             build=lambda w: ["go", "build", "-o", "ts_bin", "turnstile.go", "turnstile_fsm.go"],
             run=lambda w, a: [os.path.join(w, "ts_bin"), a]),
  "ts": dict(tool="tsc", schema="lrschema.ts", skel="turnstile.ts", impl=TS,
             build=lambda w: ["tsc", "--strict", "--target", "es2020", "--module", "commonjs",
                              "--outDir", "out", "--skipLibCheck", "turnstile.ts", "turnstile_fsm.ts"],
             run=lambda w, a: ["node", os.path.join(w, "out", "turnstile.js"), a]),
  "rs": dict(tool="rustc", schema="lrschema.rs", skel="turnstile.rs", impl=RS,
             build=lambda w: ["rustc", "--edition", "2021", "-o", "ts_bin", "turnstile.rs"],
             run=lambda w, a: [os.path.join(w, "ts_bin"), a]),
}

for lang in langs:
    sp = SPEC[lang]
    if not shutil.which(sp["tool"]):
        print("skip %s (no %s)" % (lang, sp["tool"])); continue
    work = tempfile.mkdtemp(prefix="libero-%s." % lang)
    try:
        shutil.copy(os.path.join(here, "dialogs", "turnstile.l"), work)
        p = sh([lr, "-path=" + src, "-schema=" + sp["schema"], "turnstile"], work)
        check(lang + "-generate", p.returncode == 0, p.stdout)
        if p.returncode:
            continue
        env_ok = True
        b = sh(sp["build"](work), work)
        check(lang + "-build-stubs", b.returncode == 0, b.stdout + b.stderr)
        # replace the skeleton with a real implementation
        open(os.path.join(work, sp["skel"]), "w").write(sp["impl"])
        b = sh(sp["build"](work), work)
        check(lang + "-build-impl", b.returncode == 0, b.stdout + b.stderr)
        if b.returncode:
            continue
        for arg, want in CASES:
            r = sh(sp["run"](work, arg), work, 30)
            got = r.stdout.strip()
            check("%s-run[%s]" % (lang, arg or "empty"), got == want, "got %r want %r %s" % (got, want, r.stderr))
    finally:
        shutil.rmtree(work, ignore_errors=True)
sys.exit(1 if fail else 0)
