# Generates the interpreter from the dialog, then builds and tests.
LR ?= ../../../src/lr
SRC ?= ../../../src

circuit_breaker_fsm.go: circuit_breaker.l
	$(LR) -path=$(SRC) -schema=lrschema.go -source=circuit_breaker circuit_breaker

cbproxy: circuit_breaker_fsm.go *.go
	go build -o cbproxy .

test: circuit_breaker_fsm.go
	go vet ./... && go test -count=1 ./...

clean:
	rm -f cbproxy circuit_breaker_fsm.go
