/*===========================================================================*
 *                                                                           *
 *  lrhdlr.c    :do action handlers for the Libero schema interpreter        *
 *                                                                           *
 *  FSM Code Generator.  Copyright (c) 1991-97 iMatix.                       *
 *  Licensed under the GNU General Public License v2 or the MPL v2; see      *
 *  copying and README.md.                                                   *
 *===========================================================================*/

#include "prelude.h"                    /*  Public definitions               */
#include "lrsymb.h"                     /*  Symbol table handling            */
#include "lrpriv.h"                     /*  Private definitions              */
#include "lrcodep.h"                    /*  Shared with lrcode.c             */

static void build_stub_header (char *name);
static void prtitle           (int width);

/*  ------------------------------------------------------------------------
 *  handler_for_do_state
 *
 *  :do state
 *
 *  Builds list of states.  Outputs the block for each state.
 *  Within each iteration of the loop, these variables are defined:
 *
 *      $name     - state name, formatted using current /style setting.
 *      $number   - state number 0..n-1, added to array_base
 *      $comma    - comma_before until the last iteration; then comma_last.
 */

void
handler_for_do_state (void)
{
    dbyte
        state_nbr;

    if (do_block.iteration == 0)
        do_loop_state = listhead-> child;
    else
        do_loop_state = do_loop_state-> next;

    state_nbr = do_block.iteration;
    if (state_nbr < stats-> states)
      {
        strcpy (do_block.name_symbol,
                TrueName (stats-> snames [state_nbr]));
        strcpy (do_block.comma_symbol,
               (state_nbr < stats-> states - 1? std_comma_before-> svalue:
                                                std_comma_last-> svalue));
        lr_set_ok ();
      }
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_event
 *
 *  :do event [local]
 *
 *  Builds list of events.  Outputs the block for each event.  If 'local'
 *  is specified, and in context of :do state loop, only takes events in
 *  the current state.
 *  Within each iteration of the loop, these variables are defined:
 *
 *      $name     - event name, with '_event' appended to end, and formatted
 *                  using -style setting.
 *      $number   - event number 0..n-1, added to array_base
 *      $comma    - comma_before until the last iteration; then comma_last.
 *      $next_state - next state for event, (only if local)
 */

void
handler_for_do_event (void)
{
    static Bool
        local_event_list;               /*  Do we want a local event list?   */
    dbyte
        event_nbr = 0;

    if (do_block.iteration == 0)        /*  First time - parse command       */
      {
        /*  Look for 'local' keyword                                         */
        get_next_token (WANT_ANY, CV_LC);
        if (streq (token, "local") && do_loop_state)
          {
            do_loop_event = do_loop_state-> child;
            local_event_list = TRUE;
          }
        else
            local_event_list = FALSE;
      }
    else
    if (local_event_list)
        do_loop_event = do_loop_event-> next;

    if (local_event_list)
      {
        if (do_loop_event)
          {
            event_nbr      = do_loop_event-> number;
            lr_set_ok ();
            sym_values (std_next_state, 0,
                TrueName (stats-> snames [do_loop_event-> child-> number]));
            do_loop_module = do_loop_event-> child-> next;
          }
      }
    else
      {
        event_nbr = do_block.iteration;
        if (event_nbr < stats-> events)
            lr_set_ok ();
      }
    /*  Generate event code                                                  */
    if (lr_is_ok ())
      {
        strcpy (do_block.name_symbol, stats-> enames [event_nbr]);
        strcat (do_block.name_symbol, "_event");
        strcpy (do_block.name_symbol, TrueName (do_block.name_symbol));
        strcpy (do_block.comma_symbol,
               (event_nbr < stats-> events - 1? std_comma_before-> svalue:
                                                std_comma_last-> svalue));
        check_name_length (do_block.name_symbol, "event");
      }
}

void
check_name_length (char *name, char *type)
{
    if ((streq (OPT_STYLE.value, "cobol"))
    && ((int) strlen (name) > 30))
      {
        PrintMessage (MSG_NAME_TOO_LONG, type, name);
        lr_raise_error ();
      }
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_module
 *
 *  :do module [local]
 *
 *  Builds list of modules.  Outputs the block for each module.  If 'local'
 *  is specified, and within :do event within :do state, only outputs the
 *  modules for current state/event transition.
 *  Within each iteration of the loop, these variables are defined:
 *
 *      $name     - module name, formatted using current /style setting.
 *      $number   - module number 0..n-1, added to array_base
 *      $comma    - comma_before until the last iteration; then comma_last.
 */

void
handler_for_do_module (void)
{
    static Bool
        local_module_list;              /*  Do we want a local module list?  */
    dbyte
        module_nbr = 0;

    if (do_block.iteration == 0)        /*  First time - parse command       */
      {
        /*  Look for 'local' keyword                                         */
        get_next_token (WANT_ANY, CV_LC);
        if (streq (token, "local") && do_loop_event)
          {
            do_loop_module = do_loop_event-> child-> next;
            local_module_list = TRUE;
          }
        else
            local_module_list = FALSE;
      }
    else
    if (local_module_list)
        do_loop_module = do_loop_module-> next;

    /*  Get module number, either local to event, or from loop iteration     */
    if (local_module_list)
      {
        if (do_loop_module)
          {
            module_nbr     = do_loop_module-> number;
            lr_set_ok ();
          }
      }
    else
      {
        module_nbr = do_block.iteration;
        if (module_nbr < stats-> modules)
            lr_set_ok ();
      }
    /*  Generate module code                                                 */
    if (lr_is_ok ())
      {
        strcpy (do_block.name_symbol, TrueName (stats-> mnames [module_nbr]));
        strcpy (do_block.comma_symbol,
              (module_nbr < stats-> modules - 1? std_comma_before-> svalue:
                                                 std_comma_last-> svalue));
        check_name_length (do_block.name_symbol, "module");
      }
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_action
 *
 *  :do action
 *
 *  Builds table containing one row per state, with one item per row for
 *  each event transition.  Each item is the number of an action vector.
 *  The action vectors are built using the :do vector action.
 *  Invalid state/event transitions are marked by the value of row_null.
 *
 *  Within each iteration of the loop, these variables are defined:
 *
 *      $row      - value of row, formatted according to row_first,
 *                  row_after, and row_null.
 *      $number   - state number 0..n-1, added to array_base
 *      $comma    - comma_before until the last iteration; then comma_last.
 *      $offset   - offset of start of current row, added to array_base.
 *                  The offset is counted up by 1 for each item in a row.
 *      $tally    - number of items in $row
 */

void
handler_for_do_action (void)
{
    static lrnode *state;               /*  Pointer to state in dialog list  */
    static int     offset,              /*  Offset of vector in output table */
                   vecsize;             /*  Size of vector in bytes          */

    lrnode *event,                      /*  Pointer to event                 */
           *nextstate,                  /*  Pointer to next state node       */
           *module;
    int     eventnbr,
            modnbr,
            vecnbr;
    dbyte  *nextvec;                    /*  Pointer to next vector in table  */
    ROWT   *row;                        /*  Pointer to current row block     */

    if (do_block.iteration == 0)        /*  We're called once per state      */
      {
        state   = listhead-> child;     /*  First time, iteration is zero    */
        offset  = array_base;           /*  Offset of vector in output table */
        vecsize = (stats-> maxaction + 1) * sizeof (dbyte);
      }
    if (state)                          /*  List ends when state is null     */
      {
        do_block.offset_symbol = offset;

        /*  Build-up transition buffer for this state and all events         */
        memset ((void *) transit, 0, sizeof (dbyte) * LR_EVENTMAX);
        for (event = state-> child; event; event = event-> next)
          {
            memset ((void *) actions, 0, vecsize);
            nextstate = event-> child;
            modnbr = 0;
            for (module = nextstate-> next; module; module = module-> next)
                actions [modnbr++] = module-> number;

            actions [modnbr] = 0xFFFFUL;
            nextvec = vectors + stats-> maxaction + 1;
            for (vecnbr = 0; vecnbr < vectorcnt; vecnbr++)
              {
                if (memcmp ((void *) actions, (void *) nextvec, vecsize) == 0)
                    break;
                nextvec += stats-> maxaction + 1;
              }
            /*  Vector MUST already exist; built by init_vectors             */
            ASSERT (vecnbr != vectorcnt);
            transit [event-> number] = (dbyte) (vecnbr + array_base);
          }

        /*  Format one or several row buffers for transition data            */
        clear_row_parts ();
        row = &do_block.row;
        for (eventnbr = 0; eventnbr < stats-> events; eventnbr++)
          {
            offset++;                   /*  Keep running offset              */
            sprintf (token, row_format (eventnbr),
                    (long)  row_field  (transit [eventnbr]));
            row = cat_token_to_row (row, token);
          }
        strcpy (do_block.comma_symbol,
               (state-> next? std_comma_before-> svalue:
                              std_comma_last-> svalue));
        state = state-> next;
        lr_set_ok ();
      }
}


/*  ------------------------------------------------------------------------
 *  clear_row_parts
 *
 *  Frees any row parts attached to list at row_overflow.  This function
 *  must be called before any $row symbol is built-up.  Clears the do_block
 *  row.symbol and row.tally.
 */

void
clear_row_parts (void)
{
    ROWT *next;

    *do_block.row.symbol  = 0;          /*  Start new row in any case        */
    do_block.row.tally    = 0;          /*  Initialise size counter          */
    std_overflow-> ivalue = 0;          /*  No overflow yet                  */

    while (row_overflow)                /*  Free any allocated row parts     */
      {
        next = row_overflow-> next;
        free (row_overflow);
        row_overflow = next;
      }
}


/*  Return format for row index.  If first in row, returns std_row_first,    */
/*  else returns std_row_after.                                              */

char *
row_format (int row_index)
{
    if (row_index == 0)
        return (std_row_first-> svalue);
    else
        return (std_row_after-> svalue);
}

/*  Return specified value if not 0; if 0 then return standard null value    */

int
row_field (int row_value)
{
    if (row_value == 0)
        return ((int) std_row_null-> ivalue);
    else
        return (row_value);
}


/*  Append to this row, or allocate new row block if overflow                */
/*  If row_clean is 1, removes any non-numeric data from start of overflow   */
/*  row.                                                                     */

ROWT *
cat_token_to_row (ROWT *row, char *token)
{
    if ((dbyte) (strlen (row-> symbol) + strlen (token))
      > (dbyte) (std_row_width-> ivalue))
      {
        row-> next = (ROWT *) Check (malloc (sizeof (ROWT)));
        if (row_overflow == NULL)
          {
            std_overflow-> ivalue = 1;
            row_overflow = row-> next;
          }
        row = row-> next;
        row-> next   = NULL;            /*  Initialise values in new block   */
        row-> tally  = 0;
       *row-> symbol = 0;

        if (std_row_clean-> ivalue)     /*  Clean-up overflow row if wanted  */
            while (!isdigit (*token))   /*    by removing punctuation at     */
                StrClose (token, 0);    /*    start of token                 */

      }
    strcat (row-> symbol, token);
    row-> tally++;
    return (row);
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_nextst
 *
 *  :do nextst
 *
 *  Builds table containing one row per state, with one item per row for
 *  each event transition.  Each item is the number of the next state.
 *  Invalid state/event transitions are marked by the value of row_null.
 *
 *  Within each iteration of this loop, these variables are defined:
 *
 *      $row      - value of row, formatted according to row_first,
 *                  row_after, and row_null.
 *      $number   - state number 0..n-1, added to array_base
 *      $comma    - comma_before until the last iteration; then comma_last.
 *      $offset   - offset of start of current row, added to array_base.
 *                  The offset is counted up by 1 for each item in a row.
 *      $tally    - number of items in $row
 */

void
handler_for_do_nextst (void)
{
    static lrnode *state;               /*  Pointer to state in dialog list  */
    static int    offset;               /*  Offset of vector in output table */

    lrnode *event;                      /*  Pointer to event                 */
    int    eventnbr;                    /*  Event number 0..n-1              */
    ROWT   *row;                        /*  Pointer to current row block     */

    if (do_block.iteration == 0)        /*  We're called once per state      */
      {
        state  = listhead-> child;      /*  First time, iteration is zero    */
        offset = array_base;            /*  Offset of vector in output table */
      }
    if (state)                          /*  List ends when state is null     */
      {
        do_block.offset_symbol = offset;

        /*  Build-up transition buffer for this state and all events         */

        memset ((void *) transit, 0, sizeof (dbyte) * LR_EVENTMAX);
        for (event = state-> child; event; event = event-> next)
            transit [event-> number] = event-> child-> number + array_base;

        /*  Format one or several row buffers for transition data            */

        clear_row_parts ();
        row = &do_block.row;
        for (eventnbr = 0; eventnbr < stats-> events; eventnbr++)
          {
            offset++;
            sprintf (token, row_format (eventnbr),
                    (long)  row_field  (transit [eventnbr]));

            row = cat_token_to_row (row, token);
          }
        strcpy (do_block.comma_symbol,
               (state-> next? std_comma_before-> svalue:
                              std_comma_last-> svalue));
        state = state-> next;
        lr_set_ok ();
      }
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_vector
 *
 *  :do vector
 *
 *  Builds table of action vectors.  An action vector is a list of modules
 *  executed in series for a state/event transition.  The vector table is
 *  built by the :do action block.  Duplicate vectors are collapsed.
 *
 *  Within each iteration of this loop, these variables are defined:
 *
 *      $row      - action vector, formatted according to row_first,
 *                  row_after, and row_null.
 *      $number   - vector number 0..n-1, added to array_base
 *      $comma    - comma_before until the last iteration; then comma_last.
 *      $offset   - offset of start of current row, added to array_base.
 *                  The offset is counted up by 1 for each item in a row,
 *                  including an assumed terminator value (0xFFFF).
 *      $tally    - the number of items in each row, including one
 *                  terminator value (ie. nbr items in $row + 1).
 */

void
handler_for_do_vector (void)
{
    static int  offset;                 /*  Offset of vector in output table */
    static dbyte *nextvec;              /*  Pointer to next vector in table  */

    ROWT *row;                          /*  Pointer to current row block     */
    int  vecnbr = do_block.iteration,
         modnbr;

    if (do_block.iteration == 0)        /*  We're called once per state      */
      {
        offset  = array_base;           /*  Offset of vector in output table */
        nextvec = vectors + stats-> maxaction + 1;
      }
    if (vecnbr < vectorcnt)
      {
        do_block.offset_symbol = offset;
        clear_row_parts ();
        do_block.row.tally++;           /*  Add 1 for terminator value       */
        row = &do_block.row;
        for (modnbr = 0; ; modnbr++)
          {
            offset++;
            if (nextvec [modnbr] == 0xFFFFL)
                break;
            sprintf (token, row_format (modnbr),
                    (long)  nextvec [modnbr] + array_base);
            row = cat_token_to_row (row, token);
          }
        nextvec += stats-> maxaction + 1;
        strcpy (do_block.comma_symbol,
               (vecnbr < vectorcnt - 1? std_comma_before-> svalue:
                                        std_comma_last-> svalue));
        lr_set_ok ();
      }
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_overflow
 *
 *  :do overflow
 *
 *  Within each iteration of this loop, these variables are defined:
 *
 *      $row      - overflow row, ie. part of main $row that did not fit
 *                  onto first line.
 *      $number   - iteration number 0..n-1, added to array_base
 *      $comma    - comma_before until the last iteration; then comma_last.
 *      $tally    - number of items in $row
 */

void
handler_for_do_overflow (void)
{
    static ROWT *row;                   /*  Pointer to current row block     */
    if (do_block.iteration == 0)        /*  We're called once per state      */
        row = row_overflow;

    if (row)                            /*  If more overflow, get values     */
      {                                 /*    into do_block symbols          */
        strcpy (do_block.row.symbol, row-> symbol);
        do_block.row.tally = row-> tally;
        row = row-> next;
        lr_set_ok ();
        strcpy (do_block.comma_symbol,
               (row? std_comma_before-> svalue: std_comma_last-> svalue));
      }
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_stubs
 *
 *  :do stubs [filename]...
 *
 *  Compares modules defined in $source file (or name specified after stubs
 *  action).  If any are undefined, creates stubs for those modules.
 *  This action can be placed at any point in the schema; I usually put it
 *  at the end.  It does not do any output to the current output file.
 *  If multiple filenames are specified, adds module stubs to first file,
 *  but also searches further files for existing modules.
 */

void
handler_for_do_stubs (void)
{
    static char
        flags [LR_MODULEMAX],           /*  Indicate whether modules used    */
        stubs [LR_FILENAMEMAX + 1];     /*  Actual name of stubs file        */
    static int
        newmods,                        /*  Number of new modules required   */
        modnbr;                         /*  Used to scan through modules     */
    static symbol
        *intsym;                        /*  Internal module name symbol      */

    char
        *name_ptr,                      /*  Start of name in scanned line    */
        *suffix_ptr,                    /*  Start of suffix in module line   */
        *prefix_ptr;                    /*  Start of prefix in module line   */
    int
        name_size,                      /*  Size of name, if found           */
        prefix_size,                    /*  Size of prefix in module line    */
        suffix_size;                    /*  Size of suffix in module line    */
    FILE
        *input;                         /*  Files that contain modules       */
    Bool
        module_done;                    /*  Did we output something?         */

    if ((OPT_STUBS.flags & OPT_ON) == 0)
        return;                         /*  Ignore if /nostubs used          */

    if (do_block.iteration == 0)        /*  First time - build tables        */
      {
        /*  Find all MODULE functions in input                               */
        get_next_token (WANT_FILENAME, CV_NO);
        if (strnull (token))            /*  If no filename specified,        */
            strcpy (token, stats-> source); /*  use source filename          */
        strcpy (stubs, token);          /*  Save name of file to get stubs   */

        /*  We try to match each line in the file against the pattern in     */
        /*  std_module_line. This consists of [prefix]Name[suffix] where     */
        /*  the prefix and suffix are any text, optional. Name is always     */
        /*  represented by '%s'. Eg. :set module_line = "MODULE %s () {"     */
        /*  Module name must be single word starting at %s in line.          */

        name_ptr = strstr (std_module_line-> svalue, "%s");
        if (name_ptr == NULL)
            name_ptr = std_module_line-> svalue;

        suffix_ptr = name_ptr + 2;
        prefix_ptr = std_module_line-> svalue;
        prefix_size = (int) (name_ptr - std_module_line-> svalue);
        suffix_size = strlen (suffix_ptr);

        /*  Reset module flag array to all zeroes - nothing found yet        */
        memset (flags, 0, LR_MODULEMAX);

        /*  Total number of known modules                                    */
        newmods = stats-> modules + int_tab-> size;
        /*  Process each filename in list (1 or more times through loop)     */
        while (*token != 0)
          {
            input = FileOpen (token, 'r');
            if (input == NULL)
              {
                syntax_error (lr_error_code (), MSG_SOURCE_FILE_NF, token);
                return;
              }
            while (FileRead (input, srcline))
              {
                preformat_line_if_reqd (srcline);
                StrCrop (srcline);
                name_size = strlen (srcline) - prefix_size - suffix_size;
                name_ptr = srcline + prefix_size;

                /*  Do prefix and suffix texts match?                        */
                if (name_size >= 0              /*  Line long enough for both parts  */
                &&  strncmp (prefix_ptr, srcline,              prefix_size) == 0
                &&  strncmp (suffix_ptr, name_ptr + name_size, suffix_size) == 0
                && (strchr (name_ptr, ' ') == NULL
                ||  strchr (name_ptr, ' ') >= (name_ptr + name_size)))
                  {
                    /*  Collect token from srcline at calculated posn & size */
                    strncpy (token, name_ptr, name_size);
                    token [name_size] = 0;

                    for (modnbr = 0; modnbr < stats-> modules; modnbr++)
                        if (streq (token, TrueName (stats-> mnames [modnbr]))
                        &&  flags [modnbr] == 0)
                          {
                            flags [modnbr] = 1;
                            newmods--;  /*  One less to do                   */
                            break;
                          }
                    if (modnbr >= stats-> modules)
                      {
                        for (intsym = int_tab-> syms; intsym;
                             intsym = intsym-> next)
                            if (streq (token, TrueName (intsym-> name)))
                              {
                                intsym-> flags = SYM_FLAG_FOUND;
                                newmods--;
                                break;
                              }
                        /*  'Idle' message if module not found anywhere      */
                        if ((intsym == NULL) && OPT_IDLE.flags)
                            PrintMessage (MSG_IDLE_MODULE, token);
                      }
                  }
              }
            FileClose (input);
            get_next_token (WANT_FILENAME, CV_NO);
          }
        /*  Open output stream if we are going to generate new modules       */
        if (newmods > 0)
          {
            output_stream = open_extend (stubs);
            intsym = int_tab-> syms;    /*  We'll do the :internal modules   */
            modnbr = 0;                 /*    and then the dialog modules    */
          }
      }

    /*  We come here each time through the :do stubs line...                 */
    /*  If there is anything to generate, we build the module header         */
    /*  ourselves, then return to the code generator to output the body      */
    /*  text of the module.  Module names come from 2 places: the :internal  */
    /*  symbol table and the dialog mnames table.                            */

    if (newmods > 0)
      {
        /*  Look first through :internal table for an unfound module         */
        module_done = FALSE;
        while (intsym && !module_done)
          {
            if (intsym-> flags != SYM_FLAG_FOUND)
              {
                build_stub_header (intsym-> name);
                module_done = TRUE;
              }
            intsym = intsym-> next;
          }

        /*  Now look through module names from dialog                        */
        while (modnbr < stats-> modules && !module_done)
          {
            if (flags [modnbr] == 0)
              {
                build_stub_header (stats-> mnames [modnbr]);
                module_done = TRUE;
              }
            modnbr++;
          }

        /*  If we output a header, tell the dialog to output the body        */
        if (module_done)
            lr_set_ok ();
      }
}


static void
build_stub_header (char *name)
{
    int  repcount;                      /*  Number of stub_between's         */
    char *scan;

    strcpy (do_block.name_symbol, name);
    PrintMessage (MSG_BUILDING_STUB, TrueName (do_block.name_symbol));

    strcpy (token, name);               /*  GET NAME LIKE THIS               */
    StrUpr (token);
    for (scan = token; *scan; scan++)
        if (*scan == '_' || *scan == '-')
            *scan = ' ';

    write_output_line (std_stub_before-> svalue);
    strcpy (curline, std_stub_first-> svalue);
    if (*std_stub_between-> svalue)     /*  If stub_between is not empty     */
      {                                 /*    center module name             */
        repcount = (int) std_stub_width-> ivalue
                 - strlen (std_stub_first-> svalue)
                 - strlen (std_stub_last-> svalue);
        prtitle ((int) (repcount - strlen (token) - 6 + 1) / 2);
        strcat (curline, "   ");
        strcat (curline, token);
        strcat (curline, "   ");
        prtitle ((int) (repcount - strlen (token) - 6) / 2);
      }
    else                                /*  Else print as-is                 */
        strcat (curline, token);

    strcat (curline, std_stub_last-> svalue);
    write_output_line (curline);

    /*  Format $name and $module_name for use in code block                  */
    sym_values (std_module_name, 0, ExternalName (name));
    strcpy (do_block.name_symbol, TrueName (do_block.name_symbol));
}

static void
prtitle (int width)
{
    int outlen = 0;
    int maxlen;
    int curlen = (int) strlen (curline);
    int piece  = (int) strlen (std_stub_between-> svalue);

    if (piece == 0 || width <= 0)       /*  Nothing to draw, or no room      */
        return;
    if (curlen + width + piece > LINE_MAX)
        width = LINE_MAX - curlen - piece;
    if (width <= 0)
        return;

    maxlen = width + curlen;
    while (outlen < width)
      {
        strcat (curline, std_stub_between-> svalue);
        outlen += strlen (std_stub_between-> svalue);
      }
    curline [maxlen] = 0;               /*  Truncate if longer than width    */
}


/*  ------------------------------------------------------------------------
 *  handler_for_do_while
 *
 *  :do while condition
 *
 *  Repeats while condition is true.  The condition is a logical comparison
 *  of the type accepted by :if test ...  The loop is executed 0..n times.
 *
 *  Within each iteration of this loop, these variables are defined:
 *
 *      $number   - loop iteration 0..n-1, added to array_base
 */

void
handler_for_do_while (void)
{
    if (eval_condition (curline + char_nbr) == 1)
        lr_set_ok ();
}


