# Generates the interpreter from the dialog, builds, and runs the tests.
LR ?= ../../../src/lr
SRC ?= ../../../src

smtp_server_fsm.rs: smtp_server.l
	$(LR) -path=$(SRC) -schema=lrschema.rs -source=smtp_server smtp_server

mailin: smtp_server_fsm.rs smtp_server.rs
	rustc --edition 2021 -O -o mailin smtp_server.rs

test: mailin
	python3 test_smtp.py ./mailin

clean:
	rm -f mailin smtp_server_fsm.rs
