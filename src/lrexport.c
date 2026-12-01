/*===========================================================================*
 *                                                                           *
 *  lrexport.c  Export the dialog as JSON, Graphviz, Mermaid or PlantUML     *
 *                                                                           *
 *  Written:    2026-12-02                                                   *
 *                                                                           *
 *  FSM Code Generator.  Copyright (c) 1991-97 iMatix.                       *
 *  Licensed under the GNU General Public License v2 or the MPL v2; see      *
 *  copying and README.md.                                                   *
 *===========================================================================*/

#include "prelude.h"                    /*  Public definitions               */
#include "lrpriv.h"                     /*  Private definitions              */

/*  The exported intermediate representation (IR) lists states, events and   */
/*  modules with their table numbers, plus one transition per (state, event) */
/*  pair the dialog defines.  Inherited events are already flattened in.     */
/*  Names use -style=normal, the same as -animate prints, so traces and IR   */
/*  agree.  Table numbers are those the generated tables use.                */

static char *nm             (int slot, char *name);
static void put_json_string (FILE *out, char *text);
static void put_id          (FILE *out, char *name);
static void export_json     (FILE *out, lrnode *head, lrstat *stats,
                             char *dialog);
static void export_dot      (FILE *out, lrnode *head, lrstat *stats,
                             char *dialog);
static void export_mermaid  (FILE *out, lrnode *head, lrstat *stats);
static void export_plantuml (FILE *out, lrnode *head, lrstat *stats);
static void put_modules     (FILE *out, lrnode *nextstate, char *sep,
                             char *last);

/*  Returns file extension for an export format, or NULL if unknown          */

char *lr_export_extension (char *format)
{
    if (streq (format, "json"))     return ("json");
    if (streq (format, "dot"))      return ("dot");
    if (streq (format, "mermaid"))  return ("mmd");
    if (streq (format, "plantuml")) return ("puml");
    return (NULL);
}


/*  Writes <dialog>.<ext> in the current directory.  Returns 0 if okay.      */

int lr_export_dialog (lrnode *head, lrstat *stats, char *dialog_name)
{
    char
        filename [LR_FILENAMEMAX + 1],
        *format,
        *style;
    FILE
        *out;

    ASSERT (head != NULL);
    ASSERT (stats != NULL);
    format = OPT_EXPORT.value;
    if (format == NULL || lr_export_extension (format) == NULL)
        return (-1);

    strncpy (filename, dialog_name, LR_FILENAMEMAX);
    filename [LR_FILENAMEMAX] = 0;
    StripExtension (filename);
    {
        char *slash = strrchr (filename, PATHEND);
        if (slash)                      /*  Output goes beside the cwd, not  */
            memmove (filename, slash + 1, strlen (slash));    /*  the .l   */
    }
    strncat (filename, ".",  LR_FILENAMEMAX - strlen (filename));
    strncat (filename, lr_export_extension (format),
             LR_FILENAMEMAX - strlen (filename));
    out = fopen (filename, "w");
    if (out == NULL)
      {
        PrintMessage (MSG_WRITE_ERROR, filename);
        return (-1);
      }

    style = OPT_STYLE.value;            /*  Names as -animate shows them     */
    OPT_STYLE.value = "normal";
    if (streq (format, "json"))
        export_json (out, head, stats, dialog_name);
    else
    if (streq (format, "dot"))
        export_dot (out, head, stats, dialog_name);
    else
    if (streq (format, "mermaid"))
        export_mermaid (out, head, stats);
    else
        export_plantuml (out, head, stats);
    OPT_STYLE.value = style;

    fclose (out);
    return (0);
}


/*  TrueName returns one shared buffer; keep up to three names at once       */

static char *nm (int slot, char *name)
{
    static char copies [3][LR_FILENAMEMAX + 1];

    ASSERT (slot >= 0 && slot < 3);
    strncpy (copies [slot], TrueName (name), LR_FILENAMEMAX);
    copies [slot][LR_FILENAMEMAX] = 0;
    return (copies [slot]);
}


/*  Writes text as a JSON string                                             */

static void put_json_string (FILE *out, char *text)
{
    fputc ('"', out);
    for (; *text; text++)
        if (*text == '"' || *text == '\\')
            fprintf (out, "\\%c", *text);
        else
        if ((byte) *text < 0x20)
            fprintf (out, "\\u%04x", (byte) *text);
        else
            fputc (*text, out);
    fputc ('"', out);
}

/*  Writes name as an identifier safe in Mermaid and PlantUML                */

static void put_id (FILE *out, char *name)
{
    fputc ('s', out);
    for (; *name; name++)
        fputc (isalnum ((byte) *name)? *name: '_', out);
}


static void export_json (FILE *out, lrnode *head, lrstat *stats, char *dialog)
{
    lrnode
        *state, *event, *nextstate, *module;
    int
        item;
    Bool
        first;

    fprintf (out, "{\n  \"libero_ir\": 1,\n  \"dialog\": ");
    put_json_string (out, dialog);
    fprintf (out, ",\n  \"source\": ");
    put_json_string (out, stats-> source? stats-> source: "");
    fprintf (out, ",\n  \"defaults_state\": ");
    if (stats-> defaults == LR_NULL_STATE)
        fprintf (out, "null");
    else
        fprintf (out, "%d", stats-> defaults);

    fprintf (out, ",\n  \"states\": [");
    for (item = 0; item < stats-> states; item++)
      {
        fprintf (out, "%s\n    {\"number\": %d, \"name\": ", item? ",": "", item);
        put_json_string (out, TrueName (stats-> snames [item]));
        fprintf (out, "}");
      }
    fprintf (out, "\n  ],\n  \"events\": [");
    for (item = 0; item < stats-> events; item++)
      {
        fprintf (out, "%s\n    {\"number\": %d, \"name\": ", item? ",": "", item);
        put_json_string (out, TrueName (stats-> enames [item]));
        fprintf (out, "}");
      }
    fprintf (out, "\n  ],\n  \"modules\": [");
    for (item = 0; item < stats-> modules; item++)
      {
        fprintf (out, "%s\n    {\"number\": %d, \"name\": ", item? ",": "", item);
        put_json_string (out, TrueName (stats-> mnames [item]));
        fprintf (out, "}");
      }
    fprintf (out, "\n  ],\n  \"transitions\": [");
    first = TRUE;
    for (state = head-> child; state; state = state-> next)
        for (event = state-> child; event; event = event-> next)
          {
            nextstate = event-> child;
            fprintf (out, "%s\n    {\"state\": %d, \"event\": %d, \"next\": %d, "
                          "\"modules\": [",
                     first? "": ",", state-> number, event-> number,
                     nextstate-> number);
            first = FALSE;
            for (module = nextstate-> next; module; module = module-> next)
                fprintf (out, "%s%d", module == nextstate-> next? "": ", ",
                         module-> number);
            fprintf (out, "]}");
          }
    fprintf (out, "\n  ]\n}\n");
}


/*  Writes "m1, m2" or nothing                                               */

static void put_modules (FILE *out, lrnode *nextstate, char *sep, char *last)
{
    lrnode *module;

    for (module = nextstate-> next; module; module = module-> next)
        fprintf (out, "%s%s", nm (0, module-> name),
                 module-> next? sep: last);
}


static void export_dot (FILE *out, lrnode *head, lrstat *stats, char *dialog)
{
    lrnode *state, *event, *nextstate;
    Bool    is_default;

    fprintf (out, "digraph \"%s\" {\n  rankdir=LR;\n"
                  "  node [shape=box, style=rounded];\n", dialog);
    if (head-> child)
        fprintf (out, "  start [shape=point];\n  start -> \"%s\";\n",
                 nm (0, head-> child-> name));
    for (state = head-> child; state; state = state-> next)
      {
        is_default = (stats-> defaults != LR_NULL_STATE
                   && state-> number == stats-> defaults);
        for (event = state-> child; event; event = event-> next)
          {
            nextstate = event-> child;
            fprintf (out, "  \"%s\" -> \"%s\" [label=\"%s",
                     nm (0, state-> name), nm (1, nextstate-> name),
                     nm (2, event-> name));
            if (nextstate-> next)
              {
                fprintf (out, " / ");
                put_modules (out, nextstate, ", ", "");
              }
            fprintf (out, "\"%s];\n", is_default? ", style=dashed": "");
          }
      }
    fprintf (out, "}\n");
}


static void export_mermaid (FILE *out, lrnode *head, lrstat *stats)
{
    lrnode *state, *event, *nextstate;

    fprintf (out, "stateDiagram-v2\n");
    for (state = head-> child; state; state = state-> next)
      {
        fprintf (out, "    state \"%s\" as ", nm (0, state-> name));
        put_id (out, state-> name);
        fprintf (out, "\n");
      }
    if (head-> child)
      {
        fprintf (out, "    [*] --> ");
        put_id (out, head-> child-> name);
        fprintf (out, "\n");
      }
    for (state = head-> child; state; state = state-> next)
        for (event = state-> child; event; event = event-> next)
          {
            nextstate = event-> child;
            fprintf (out, "    ");
            put_id (out, state-> name);
            fprintf (out, " --> ");
            put_id (out, nextstate-> name);
            fprintf (out, ": %s", nm (0, event-> name));
            if (nextstate-> next)
              {
                fprintf (out, " / ");
                put_modules (out, nextstate, ", ", "");
              }
            fprintf (out, "\n");
          }
    (void) stats;
}


static void export_plantuml (FILE *out, lrnode *head, lrstat *stats)
{
    lrnode *state, *event, *nextstate;

    fprintf (out, "@startuml\n");
    for (state = head-> child; state; state = state-> next)
      {
        fprintf (out, "state \"%s\" as ", nm (0, state-> name));
        put_id (out, state-> name);
        fprintf (out, "\n");
      }
    if (head-> child)
      {
        fprintf (out, "[*] --> ");
        put_id (out, head-> child-> name);
        fprintf (out, "\n");
      }
    for (state = head-> child; state; state = state-> next)
        for (event = state-> child; event; event = event-> next)
          {
            nextstate = event-> child;
            put_id (out, state-> name);
            fprintf (out, " --> ");
            put_id (out, nextstate-> name);
            fprintf (out, " : %s", nm (0, event-> name));
            if (nextstate-> next)
              {
                fprintf (out, " / ");
                put_modules (out, nextstate, ", ", "");
              }
            fprintf (out, "\n");
          }
    fprintf (out, "@enduml\n");
    (void) stats;
}
