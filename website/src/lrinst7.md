---
title: "Installing the VAX/VMS Kit"
revised: "28 Dec 1996"
author: "Pieter Hintjens"
first: "lrinst.htm"
prev: "lrinst6.htm"
next: "lrinst8.htm"
last: "lrinst9.htm"
---

## [Installing the VAX/VMS Kit]{#TOC11}

To install Libero for Digital OpenVMS you can either download the [binary kit for VAX/VMS](/pub/libero/bin/lrvax.zip) or the source kit, if you have a C compiler (Vax C, Dec C, or GNU gcc). Currently we do not have a binary kit for Alpha OpenVMS - you must build from the source kit. To rebuild from the source kit, download [/pub/libero/src/lrsrc232.zip](/pub/libero/src/lrsrc232.zip) and place it into a working directory. You need the unzip tool to extract it:

        $ set def [.temp]
        $ create/dir []
        $ ... upload LRSRCxxx.ZIP into this directory
        $ unzip -a -o lrsrc232
        $ @buildvax.txt

If you do not have Unzip on your VMS system, consider installing it - it is well worth the bother. You can also unzip the sources on a PC and upload them from there.

The file `BUILDVAX.TXT` is a procedure that compiles and links Libero. Run it (`@buildvax.txt`). Then copy these files into an installation directory which is world-readable:

- `LR.EXE` - the executable Libero program
- `LRMESG.TXT` - the message file
- `LRSCHEMA.*` - the code-generation schemas
- `LR.INI` - default initialisation file

To run Libero your `LOGIN.COM` file must include these lines:

        $ define/nolog path "directory";  ! name of Libero directory
        $ lr :== $$disk[directory]lr.exe
