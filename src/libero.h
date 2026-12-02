/*  libero.h  Public interface of liblibero.a                                */
#ifndef LIBERO_H_INCLUDED
#define LIBERO_H_INCLUDED

#ifdef __cplusplus
extern "C" {
#endif

/*  Runs Libero as the command line would: argv [0] is ignored, the rest are */
/*  options and dialog files.  Returns the exit status (0 ok, 1 error, 3 if  */
/*  -lint found something).  argv is not modified.  Output files are written */
/*  to the current directory; messages go to stdout and stderr.              */
/*                                                                           */
/*  Not thread-safe: Libero keeps its options and tables in globals.  Calls  */
/*  may be repeated one after another.  A fatal error ends the call, not the */
/*  host process, but memory the aborted run held is not reclaimed.          */
int lr_run (int argc, char *argv []);

#ifdef __cplusplus
}
#endif
#endif
