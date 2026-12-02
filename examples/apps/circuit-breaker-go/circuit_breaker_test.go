package main

import (
	"bufio"
	"bytes"
	"fmt"
	"math/rand"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
)

// oracle is a plain circuit breaker written without the dialog. It sees the
// same commands and says what the proxy should print. A path ending in /ok
// succeeds and anything else fails.
func oracle(cmds []string, threshold, coolDown int) (lines []string, calls int) {
	state, failures, ticks := "closed", 0, 0
	say := func(s string) { lines = append(lines, s) }
	open := func() { state, ticks = "open", 0; say("breaker opened") }
	for _, c := range cmds {
		f := strings.Fields(c)
		switch {
		case f[0] == "tick":
			if state == "open" {
				ticks++
				if ticks >= coolDown {
					state = "half-open"
					say("breaker half-open")
				}
			}
		case state == "open":
			say("rejected " + f[1])
		default:
			calls++
			good := strings.HasSuffix(f[1], "/ok")
			if good {
				say("ok " + f[1])
			} else {
				say("fail " + f[1])
			}
			switch {
			case state == "half-open" && good:
				state, failures = "closed", 0
				say("breaker closed")
			case state == "half-open":
				open()
			case good:
				failures = 0
			default:
				failures++
				if failures >= threshold {
					open()
				}
			}
		}
	}
	return
}

// drive runs the real program (the interpreter and the module code) on cmds
// against srv and returns what it printed.
func drive(t *testing.T, srv *httptest.Server, cmds []string, th, cd int) []string {
	t.Helper()
	baseURL, threshold, coolDown = srv.URL, th, cd
	in = bufio.NewReader(strings.NewReader(strings.Join(cmds, "\n") + "\nquit\n"))
	var buf bytes.Buffer
	out = &buf
	run()
	s := strings.TrimSpace(buf.String())
	if s == "" {
		return nil
	}
	return strings.Split(s, "\n")
}

func newServer(hits *int64) *httptest.Server {
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt64(hits, 1)
		if strings.HasSuffix(r.URL.Path, "/ok") {
			fmt.Fprint(w, "fine")
			return
		}
		http.Error(w, "boom", 503)
	}))
}

func TestOpensAfterThresholdAndRecovers(t *testing.T) {
	var hits int64
	srv := newServer(&hits)
	defer srv.Close()
	got := drive(t, srv, []string{
		"GET /a/bad", "GET /a/bad", "GET /a/bad", // opens on the third failure
		"GET /a/ok",    // rejected
		"tick", "tick", // half-open
		"GET /a/ok", // probe succeeds, closes
		"GET /a/ok",
	}, 3, 2)
	want := []string{
		"fail /a/bad", "fail /a/bad", "fail /a/bad", "breaker opened",
		"rejected /a/ok", "breaker half-open",
		"ok /a/ok", "breaker closed", "ok /a/ok",
	}
	if strings.Join(got, "|") != strings.Join(want, "|") {
		t.Fatalf("got %q\nwant %q", got, want)
	}
	if hits != 5 {
		t.Fatalf("service saw %d calls, want 5 (the rejected one must not reach it)", hits)
	}
}

func TestFailedProbeReopens(t *testing.T) {
	var hits int64
	srv := newServer(&hits)
	defer srv.Close()
	got := drive(t, srv, []string{"GET /bad", "GET /bad", "tick", "GET /bad", "GET /ok"}, 2, 1)
	want := "fail /bad|fail /bad|breaker opened|breaker half-open|fail /bad|breaker opened|rejected /ok"
	if strings.Join(got, "|") != want {
		t.Fatalf("got %q", got)
	}
}

func TestUnreachableServiceCountsAsFailure(t *testing.T) {
	srv := httptest.NewServer(http.NotFoundHandler())
	url := srv.URL
	srv.Close() // nothing listening any more
	srv2 := &httptest.Server{URL: url}
	got := drive(t, srv2, []string{"GET /x", "GET /x"}, 2, 1)
	if strings.Join(got, "|") != "fail /x|fail /x|breaker opened" {
		t.Fatalf("got %q", got)
	}
}

// The program must match the oracle on arbitrary command sequences, and the
// service must see exactly the calls the oracle says were admitted.
func TestAgreesWithOracleOnRandomRuns(t *testing.T) {
	var hits int64
	srv := newServer(&hits)
	defer srv.Close()
	rng := rand.New(rand.NewSource(7))
	cmdPool := []string{"GET /s/ok", "GET /s/bad", "tick"}
	for run := 0; run < 150; run++ {
		th, cd := 1+rng.Intn(4), 1+rng.Intn(3)
		n := 1 + rng.Intn(40)
		cmds := make([]string, n)
		for i := range cmds {
			// Skew toward failures and ticks so every state gets visited.
			switch r := rng.Intn(10); {
			case r < 4:
				cmds[i] = cmdPool[1]
			case r < 6:
				cmds[i] = cmdPool[0]
			default:
				cmds[i] = cmdPool[2]
			}
		}
		hits = 0
		got := drive(t, srv, cmds, th, cd)
		want, calls := oracle(cmds, th, cd)
		if strings.Join(got, "|") != strings.Join(want, "|") {
			t.Fatalf("run %d (threshold %d, cool-down %d)\ncmds %q\ngot  %q\nwant %q", run, th, cd, cmds, got, want)
		}
		if int(hits) != calls {
			t.Fatalf("run %d: service saw %d calls, oracle admitted %d", run, hits, calls)
		}
	}
}
