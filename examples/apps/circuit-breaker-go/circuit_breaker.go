// cbproxy: a circuit breaker in front of an HTTP service.
//
// Reads commands from stdin, one per line:
//
//	GET /path   call the service (through the breaker)
//	tick        the clock advances one unit
//	quit        stop (end of input also stops)
//
// and prints one line per outcome: "ok /path", "fail /path", "rejected /path",
// and "breaker opened|half-open|closed" when the state changes. The dialog in
// circuit_breaker.l decides what happens; the functions below do the work.
package main

import (
	"bufio"
	"fmt"
	"io"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"
)

// Settings and the program's data.
var (
	baseURL   = "http://127.0.0.1:8080"
	threshold = 3 // consecutive failures that open the breaker
	coolDown  = 2 // ticks to stay open
	client    = &http.Client{Timeout: 2 * time.Second}

	in            = bufio.NewReader(os.Stdin)
	out io.Writer = os.Stdout

	failures int
	ticks    int
	pending  string // path of the call being made
)

func main() {
	if v := os.Getenv("CB_BASE"); v != "" {
		baseURL = strings.TrimRight(v, "/")
	}
	if v, err := strconv.Atoi(os.Getenv("CB_THRESHOLD")); err == nil && v > 0 {
		threshold = v
	}
	if v, err := strconv.Atoi(os.Getenv("CB_COOLDOWN")); err == nil && v > 0 {
		coolDown = v
	}
	run()
}

func say(format string, args ...any) { fmt.Fprintf(out, format+"\n", args...) }

//////////////////////////   INITIALISE THE PROGRAM   //////////////////////////

func initialise_the_program() {
	failures, ticks, pending = 0, 0, ""
	the_next_event = ok_event
}

///////////////////////////   GET EXTERNAL EVENT   ////////////////////////////

// Reads the next command. Unknown lines are skipped.
func get_external_event() {
	for {
		line, err := in.ReadString('\n')
		f := strings.Fields(line)
		switch {
		case len(f) == 2 && strings.EqualFold(f[0], "GET"):
			pending = f[1]
			the_next_event = call_requested_event
			return
		case len(f) == 1 && strings.EqualFold(f[0], "tick"):
			the_next_event = tick_event
			return
		case len(f) == 1 && strings.EqualFold(f[0], "quit"):
			the_next_event = quit_event
			return
		}
		if err != nil { // end of input, nothing usable left
			the_next_event = quit_event
			return
		}
	}
}

//////////////////////////   TERMINATE THE PROGRAM   ///////////////////////////

func terminate_the_program() {
	the_next_event = terminate_event
}

// call asks the service and raises the event for the outcome.
func call() {
	resp, err := client.Get(baseURL + pending)
	if err == nil {
		io.Copy(io.Discard, resp.Body)
		resp.Body.Close()
	}
	if err == nil && resp.StatusCode < 300 {
		say("ok %s", pending)
		the_next_event = call_succeeded_event
		return
	}
	say("fail %s", pending)
	the_next_event = call_failed_event
}

////////////////////////////////   ADMIT CALL   ///////////////////////////////

func admit_call() {
	call()
}

///////////////////////////////   ADMIT PROBE   ///////////////////////////////

func admit_probe() {
	call() // half-open: one real call decides whether to close again
}

///////////////////////////////   REJECT CALL   ///////////////////////////////

func reject_call() {
	say("rejected %s", pending)
}

//////////////////////////////   RESET FAILURES   /////////////////////////////

func reset_failures() {
	failures = 0
}

//////////////////////////////   COUNT FAILURE   //////////////////////////////

func count_failure() {
	// raises Threshold-Reached once enough failures have piled up
	failures++
	if failures >= threshold {
		the_next_event = threshold_reached_event
	}
}

/////////////////////////////   START COOL DOWN   /////////////////////////////

func start_cool_down() {
	ticks = 0
}

/////////////////////////////   CHECK COOL DOWN   /////////////////////////////

func check_cool_down() {
	// runs on every tick while open
	ticks++
	if ticks >= coolDown {
		the_next_event = cool_down_elapsed_event
	}
}

//////////////////////////////   NOTIFY OPENED   //////////////////////////////

func notify_opened() {
	say("breaker opened")
}

/////////////////////////////   NOTIFY HALF OPEN   ////////////////////////////

func notify_half_open() {
	say("breaker half-open")
}

//////////////////////////////   NOTIFY CLOSED   //////////////////////////////

func notify_closed() {
	say("breaker closed")
}
