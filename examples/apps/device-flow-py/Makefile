# Generates the interpreter from the dialog, then runs the tests.
LR ?= ../../../src/lr
SRC ?= ../../../src

device_flow_fsm.py: device_flow.l
	$(LR) -path=$(SRC) -schema=lrschema.py -source=device_flow device_flow

test: device_flow_fsm.py
	python3 test_device_flow.py

clean:
	rm -f device_flow_fsm.py
	rm -r __pycache__ 2>/dev/null || true
