# Generates the two interpreters from their dialogs, then runs the tests.
LR ?= ../../../src/lr
SRC ?= ../../../src

%_fsm.py: %.l
	$(LR) -path=$(SRC) -schema=lrschema.py -source=$* $*

test: payment_intent_fsm.py webhook_delivery_fsm.py
	PYTHONDONTWRITEBYTECODE=1 python3 test_payments.py

clean:
	rm -f payment_intent_fsm.py webhook_delivery_fsm.py
	rm -r __pycache__ 2>/dev/null || true
