/*  Links liblibero.a and calls lr_run: twice successfully, then with bad    */
/*  input.  Usage: libmode <src dir> <dialog.l>; run in a scratch directory. */
#include <stdio.h>
#include <string.h>
#include "libero.h"

int main (int argc, char *argv [])
{
    char path [512], *a [8];
    int rc, bad = 0;

    if (argc < 3)
        return 2;
    snprintf (path, sizeof path, "-path=%s", argv [1]);
    a [0] = "lr"; a [1] = path; a [2] = "-export=json"; a [3] = argv [2];
    rc = lr_run (4, a);
    if (rc != 0) { printf ("FAIL export rc=%d\n", rc); bad = 1; }
    a [2] = "-lint";
    rc = lr_run (4, a);
    if (rc != 0) { printf ("FAIL lint rc=%d\n", rc); bad = 1; }
    a [1] = "-path=/nonexistent";       /*  message file missing: fatal      */
    rc = lr_run (4, a);
    if (rc == 0) { printf ("FAIL fatal error reported success\n"); bad = 1; }
    if (strcmp (a [1], "-path=/nonexistent")) { printf ("FAIL argv modified\n"); bad = 1; }
    printf (bad? "libmode FAILED\n": "libmode ok\n");
    return bad;
}
