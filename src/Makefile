# Libero build.  Usage: make [CC=...] [PREFIX=/usr/local] [SAN=1]
CC      ?= cc
CFLAGS  ?= -O2 -g
CFLAGS  += $(CPPFLAGS) -std=c11 -Wall -Wextra -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=2
ifdef SAN
CFLAGS  += -fsanitize=address,undefined -fno-omit-frame-pointer
endif
PREFIX  ?= /usr/local
# lr finds lrmesg.txt and the schemas via PATH, so they live beside the binary
LIBDIR  ?= $(PREFIX)/bin
MANDIR  ?= $(PREFIX)/share/man/man1

LIBSRCS = lr.c lrcalc.c lrcode.c lrhdlr.c lrexport.c lrlint.c lreval.c lrfree.c lrglib.c lrlibr.c \
       lrload.c lroptn.c lrsort.c lrsymb.c lrdump.c
LIBOBJS = $(LIBSRCS:.c=.o)
DATA = lrmesg.txt lrschema.*

.PHONY: all lib install test test-san clean
all: lr
lib: liblibero.a

lr: lrmain.o liblibero.a
	$(CC) $(CFLAGS) lrmain.o liblibero.a -o $@

liblibero.a: $(LIBOBJS)
	rm -f $@
	ar rcs $@ $(LIBOBJS)

%.o: %.c prelude.h lrpriv.h lrcodep.h lrglib.h lroptn.h lrsymb.h
	$(CC) $(CFLAGS) -c $< -o $@

install: lr
	install -d $(PREFIX)/bin $(LIBDIR)
	install lr $(PREFIX)/bin/lr
	install -m 644 $(DATA) $(LIBDIR)/
	install -d $(MANDIR)
	install -m 644 lr.1 $(MANDIR)/lr.1

test: lr
	SAN=$(SAN) sh ../tests/run.sh ./lr

# Rebuild with ASan and UBSan, then run the golden tests.  Catches memory
# errors that leave the generated output unchanged.
test-san:
	$(MAKE) -B SAN=1 test

clean:
	rm -f $(LIBOBJS) lrmain.o liblibero.a lr
