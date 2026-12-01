# Libero build.  Usage: make [CC=...] [PREFIX=/usr/local] [SAN=1]
CC      ?= cc
CFLAGS  ?= -O2 -g
CFLAGS  += -std=c11 -Wall -Wextra -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=2
ifdef SAN
CFLAGS  += -fsanitize=address,undefined -fno-omit-frame-pointer
endif
PREFIX  ?= /usr/local
# lr finds lrmesg.txt and the schemas via PATH, so they live beside the binary
LIBDIR  ?= $(PREFIX)/bin

SRCS = lr.c lrcalc.c lrcode.c lrhdlr.c lrexport.c lrlint.c lreval.c lrfree.c lrglib.c lrlibr.c \
       lrload.c lroptn.c lrsort.c lrsymb.c lrdump.c
OBJS = $(SRCS:.c=.o)
DATA = lrmesg.txt lrschema.*

.PHONY: all install test test-san clean
all: lr

lr: $(OBJS)
	$(CC) $(CFLAGS) $(OBJS) -o $@

%.o: %.c prelude.h lrpriv.h lrcodep.h lrglib.h lroptn.h lrsymb.h
	$(CC) $(CFLAGS) -c $< -o $@

install: lr
	install -d $(PREFIX)/bin $(LIBDIR)
	install lr $(PREFIX)/bin/lr
	install -m 644 $(DATA) $(LIBDIR)/

test: lr
	sh ../tests/run.sh ./lr

# Rebuild with ASan and UBSan, then run the golden tests.  Catches memory
# errors that leave the generated output unchanged.
test-san:
	$(MAKE) -B SAN=1 test

clean:
	rm -f $(OBJS) lr
