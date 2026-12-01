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
  lr.run();
}
export function initialise_the_program(): void { lr.st.the_next_event = lr.ok_event; }
export function get_external_event(): void { lr.st.the_next_event = lr.quit_event; }
export function terminate_the_program(): void {
  lr.st.the_next_event = lr.terminate_event;
  process.stdout.write(`coins=${coins} violations=${viol} bad=${bad} tally=${tally}\n`);
}
export function get_next_input(): void {
  if (pos >= input.length) { lr.st.the_next_event = lr.quit_event; return; }
  const c = input[pos++];
  if (c === "c") lr.st.the_next_event = lr.coin_event;
  else if (c === "p") lr.st.the_next_event = lr.push_event;
  else if (c === "q") lr.st.the_next_event = lr.quit_event;
  else lr.raise_exception(lr.error_event);
}
export function tally_input(): void { tally++; }
export function count_coin(): void { coins++; }
export function count_violation(): void { viol++; }
export function report_bad_input(): void { bad++; }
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


SUB_GO = r'''package main

import (
	"fmt"
	"strings"
)

var step int
var trace []string

func main() { run() }
func initialise_the_program() { the_next_event = ok_event }
func get_external_event() {
	seq := []int{go_event, done_event, quit_event}
	if step < len(seq) {
		the_next_event = seq[step]
	} else {
		the_next_event = quit_event
	}
	step++
}
func terminate_the_program() {
	the_next_event = terminate_event
	fmt.Println(strings.Join(trace, " "))
}
func note_start() { trace = append(trace, "start") }
func note_enter() { trace = append(trace, "enter") }
func note_leave() { trace = append(trace, "leave") }
func note_back()  { trace = append(trace, "back") }
func note_error() { trace = append(trace, "error") }
'''

SUB_TS = r'''import * as lr from "./subcall_fsm";
declare const process: { stdout: { write(s: string): void } };
let step = 0;
const trace: string[] = [];
export function main(): void { lr.run(); }
export function initialise_the_program(): void { lr.st.the_next_event = lr.ok_event; }
export function get_external_event(): void {
  const seq = [lr.go_event, lr.done_event, lr.quit_event];
  lr.st.the_next_event = step < seq.length ? seq[step] : lr.quit_event;
  step++;
}
export function terminate_the_program(): void {
  lr.st.the_next_event = lr.terminate_event;
  process.stdout.write(trace.join(" ") + "\n");
}
export function note_start(): void { trace.push("start"); }
export function note_enter(): void { trace.push("enter"); }
export function note_leave(): void { trace.push("leave"); }
export function note_back(): void { trace.push("back"); }
export function note_error(): void { trace.push("error"); }
main();
'''

SUB_RS = r'''#![allow(non_snake_case, dead_code)]
mod subcall_fsm;
use subcall_fsm as lr;

#[derive(Default)]
pub struct Ctx { step: usize, trace: Vec<&'static str> }

fn main() {
    let mut fsm = lr::Fsm::new(Ctx::default());
    lr::run(&mut fsm);
}
fn initialise_the_program(lr: &mut lr::Fsm) { lr.the_next_event = lr::ok_event; }
fn get_external_event(lr: &mut lr::Fsm) {
    let seq = [lr::go_event, lr::done_event, lr::quit_event];
    lr.the_next_event = if lr.ctx.step < seq.len() { seq[lr.ctx.step] } else { lr::quit_event };
    lr.ctx.step += 1;
}
fn terminate_the_program(lr: &mut lr::Fsm) {
    lr.the_next_event = lr::terminate_event;
    println!("{}", lr.ctx.trace.join(" "));
}
fn note_start(lr: &mut lr::Fsm) { lr.ctx.trace.push("start"); }
fn note_enter(lr: &mut lr::Fsm) { lr.ctx.trace.push("enter"); }
fn note_leave(lr: &mut lr::Fsm) { lr.ctx.trace.push("leave"); }
fn note_back(lr: &mut lr::Fsm) { lr.ctx.trace.push("back"); }
fn note_error(lr: &mut lr::Fsm) { lr.ctx.trace.push("error"); }
'''

SPEC = {
  "go": dict(tool="go", schema="lrschema.go", ext="go",
             impl={"turnstile": GO, "subcall": SUB_GO},
             build=lambda n: ["go", "build", "-o", "bin", n + ".go", n + "_fsm.go"],
             run=lambda w, n, a: [os.path.join(w, "bin")] + a),
  "ts": dict(tool="tsc", schema="lrschema.ts", ext="ts",
             impl={"turnstile": TS, "subcall": SUB_TS},
             build=lambda n: ["tsc", "--strict", "--target", "es2020", "--module", "commonjs",
                              "--outDir", "out", "--skipLibCheck", n + ".ts", n + "_fsm.ts"],
             run=lambda w, n, a: ["node", os.path.join(w, "out", n + ".js")] + a),
  "rs": dict(tool="rustc", schema="lrschema.rs", ext="rs",
             impl={"turnstile": RS, "subcall": SUB_RS},
             build=lambda n: ["rustc", "--edition", "2021", "-o", "bin", n + ".rs"],
             run=lambda w, n, a: [os.path.join(w, "bin")] + a),
}

SCENARIOS = {  # dialog -> list of (argument list, expected output)
  "turnstile": [([a], w) for a, w in CASES],
  "subcall": [([], "start enter leave back")],
}

for lang in langs:
    sp = SPEC[lang]
    if not shutil.which(sp["tool"]):
        print("skip %s (no %s)" % (lang, sp["tool"])); continue
    for name, runs in SCENARIOS.items():
        work = tempfile.mkdtemp(prefix="libero-%s." % lang)
        try:
            shutil.copy(os.path.join(here, "dialogs", name + ".l"), work)
            p = sh([lr, "-path=" + src, "-schema=" + sp["schema"], name], work)
            tag = "%s-%s" % (lang, name)
            check(tag + "-generate", p.returncode == 0, p.stdout)
            if p.returncode:
                continue
            b = sh(sp["build"](name), work)
            check(tag + "-build-stubs", b.returncode == 0, b.stdout + b.stderr)
            open(os.path.join(work, name + "." + sp["ext"]), "w").write(sp["impl"][name])
            b = sh(sp["build"](name), work)
            check(tag + "-build-impl", b.returncode == 0, b.stdout + b.stderr)
            if b.returncode:
                continue
            for args, want in runs:
                r = sh(sp["run"](work, name, args), work, 30)
                got = r.stdout.strip()
                check("%s-run[%s]" % (tag, "".join(args) or "empty"), got == want,
                      "got %r want %r %s" % (got, want, r.stderr))
        finally:
            shutil.rmtree(work, ignore_errors=True)
sys.exit(1 if fail else 0)
