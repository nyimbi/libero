---
title: "Installing the 32-bit MS-DOS Kit"
revised: "28 Dec 1996"
author: "Pieter Hintjens"
first: "lrinst.htm"
prev: "lrinst4.htm"
next: "lrinst6.htm"
last: "lrinst9.htm"
---

## [Installing the 32-bit MS-DOS Kit]{#TOC9}

Download [Libero for MS-DOS](/pub/libero/bin/lrdos32.zip). This was compiled with Microsoft VC 4.0 as a \'console application\'.

Create a new directory and extract `lrdos32.zip` there. This creates the set of files that you need to run Libero under Windows 95 or Windows NT in a DOS box. You must either add this new directory to your path, or copy certain Libero files into a directory (like `C:\UTILS`) which is already on your path:

- `LR32.EXE` - the executable Libero program
- `LRMESG.TXT` - the message file
- `LRSCHEMA.*` - the code-generation schemas
- `LR.INI` - default initialisation file

LR32.EXE supports long filenames and mixed-case filenames.
