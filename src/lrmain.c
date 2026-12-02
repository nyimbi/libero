/*  lrmain.c  Command-line entry point; everything else is in liblibero.a    */

#include "prelude.h"
#include "lrpriv.h"

int
main (int argc, char *argv [])
{
    return (lr_run (argc, argv));
}
