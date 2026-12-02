/*===========================================================================*
 *                                                                           *
 *  lrlint.c    Static checks on a loaded and sorted dialog                  *
 *                                                                           *
 *  Written:    2026-12-02                                                   *
 *                                                                           *
 *  FSM Code Generator.  Copyright (c) 1991-97 iMatix.                       *
 *  Licensed under the GNU General Public License v2 or the MPL v2; see      *
 *  copying and README.md.                                                   *
 *===========================================================================*/

#include "prelude.h"                    /*  Public definitions               */
#include "lrpriv.h"                     /*  Private definitions              */

/*  Checks, each reported as 'file: warning: text':                          */
/*                                                                           */
/*    unreachable    a state no sequence of events can enter                 */
/*    dead end       a state that defines no events, when no defaults state  */
/*                   handles events for it                                   */
/*    no exit        a state from which no module named like 'terminate'     */
/*                   is reachable (a trap: the program cannot end)           */
/*    dead default   a defaults-state event every other state also handles   */
/*    call/return    Dialog-Call without Dialog-Return, or the reverse       */
/*                                                                           */
/*  The defaults state is reachable from every state by design, so every     */
/*  state its events lead to counts as reachable.  A module is a terminator  */
/*  if its name contains 'terminate' or 'quit', in any style.                */

static Bool  is_terminator (char *name);
static char *lowered       (char *name);

#define MAXST   LR_STATEMAX


/*  Returns lowercase copy of name with '-' and '_' removed                  */

static char *lowered (char *name)
{
    static char buffer [LR_FILENAMEMAX + 1];
    int         len = 0;

    for (; *name && len < LR_FILENAMEMAX; name++)
        if (*name != '-' && *name != '_')
            buffer [len++] = (char) tolower ((byte) *name);
    buffer [len] = 0;
    return (buffer);
}

static Bool is_terminator (char *name)
{
    char *flat = lowered (name);

    return (strstr (flat, "terminate") != NULL || strstr (flat, "quit") != NULL);
}


/*  Returns number of findings; prints each one to stderr                    */

int lr_lint_dialog (lrnode *head, lrstat *stats, char *dialog_name)
{
    static Bool
        reached [MAXST],                /*  Reachable from first state       */
        can_end [MAXST];                /*  Some terminator reachable        */
    lrnode
        *state, *event, *nextstate, *module;
    int
        findings = 0,
        item,
        changed,
        calls = 0,
        returns = 0;
    Bool
        any_terminator = FALSE,
        returns_here,
        caller_ends,
        defaults_handle_events;

    ASSERT (head != NULL);
    ASSERT (stats != NULL);
    if (stats-> states == 0 || stats-> states > MAXST)
        return (0);

    memset (reached,   0, sizeof (reached));
    memset (can_end,   0, sizeof (can_end));
    /*  Reachability: flood from the first state; the defaults state is      */
    /*  entered from anywhere, so it is a root too                           */
    reached [head-> child-> number] = TRUE;
    if (stats-> defaults != LR_NULL_STATE)
        reached [stats-> defaults] = TRUE;
    do
      {
        changed = 0;
        for (state = head-> child; state; state = state-> next)
            if (reached [state-> number])
                for (event = state-> child; event; event = event-> next)
                  {
                    nextstate = event-> child;
                    if (nextstate-> number < MAXST
                    && !reached [nextstate-> number])
                      {
                        reached [nextstate-> number] = TRUE;
                        changed = 1;
                      }
                  }
      } while (changed);

    /*  Terminators: which states have a transition running one?             */
    for (state = head-> child; state; state = state-> next)
        for (event = state-> child; event; event = event-> next)
            for (module = event-> child-> next; module; module = module-> next)
              {
                if (is_terminator (module-> name))
                  {
                    can_end [state-> number] = TRUE;
                    any_terminator = TRUE;
                  }
                if (streq (lowered (module-> name), "dialogcall"))
                    calls++;
                if (streq (lowered (module-> name), "dialogreturn"))
                    returns++;
              }
    /*  Propagate: a state that can reach a state that can end can end.      */
    /*  The defaults state's terminators apply to every state                */
    if (stats-> defaults != LR_NULL_STATE && can_end [stats-> defaults])
        for (item = 0; item < stats-> states; item++)
            can_end [item] = TRUE;
    do
      {
        changed = 0;
        /*  A state that runs Dialog-Return resumes its caller, so it can    */
        /*  end if any state that runs Dialog-Call can                       */
        caller_ends = FALSE;
        for (state = head-> child; state; state = state-> next)
            for (event = state-> child; event; event = event-> next)
                for (module = event-> child-> next; module; module = module-> next)
                    if (streq (lowered (module-> name), "dialogcall")
                    &&  can_end [state-> number])
                        caller_ends = TRUE;
        for (state = head-> child; state; state = state-> next)
            if (!can_end [state-> number])
                for (event = state-> child; event; event = event-> next)
                  {
                    returns_here = FALSE;
                    for (module = event-> child-> next; module; module = module-> next)
                        if (streq (lowered (module-> name), "dialogreturn"))
                            returns_here = TRUE;
                    if (can_end [event-> child-> number]
                    || (returns_here && caller_ends))
                      {
                        can_end [state-> number] = TRUE;
                        changed = 1;
                        break;
                      }
                  }
      } while (changed);

    /*  A state with no events of its own is a final state, not a dead end,   */
    /*  when the defaults state still handles events for it                   */
    defaults_handle_events = FALSE;
    if (stats-> defaults != LR_NULL_STATE)
        for (state = head-> child; state; state = state-> next)
            if (state-> number == stats-> defaults && state-> child != NULL)
                defaults_handle_events = TRUE;

    for (state = head-> child; state; state = state-> next)
      {
        /*  The defaults state is a fallback, never a state the machine      */
        /*  rests in, so its own reachability and exits are not judged       */
        if (stats-> defaults != LR_NULL_STATE
        &&  state-> number == stats-> defaults)
            continue;
        if (!reached [state-> number])
          {
            fprintf (stderr, "%s: warning: state '%s' is unreachable\n",
                     dialog_name, TrueName (state-> name));
            findings++;
          }
        if (state-> child == NULL && !defaults_handle_events)
          {
            fprintf (stderr, "%s: warning: state '%s' defines no events\n",
                     dialog_name, TrueName (state-> name));
            findings++;
          }
        else
        if (any_terminator && !can_end [state-> number])
          {
            fprintf (stderr, "%s: warning: no path from state '%s' to a "
                             "terminating module\n",
                     dialog_name, TrueName (state-> name));
            findings++;
          }
      }
    /*  A defaults handler is dead when every other state defines the event     */
    if (stats-> defaults != LR_NULL_STATE)
        for (state = head-> child; state; state = state-> next)
            if (state-> number == stats-> defaults)
                for (event = state-> child; event; event = event-> next)
                  {
                    Bool shadowed = TRUE;
                    lrnode *other, *oe;

                    for (other = head-> child; other; other = other-> next)
                      {
                        Bool has = FALSE;

                        if (other == state)
                            continue;
                        for (oe = other-> child; oe; oe = oe-> next)
                            if (oe-> number == event-> number)
                                has = TRUE;
                        if (!has)
                            shadowed = FALSE;
                      }
                    if (shadowed && head-> child != state
                    &&  head-> child-> next != NULL)
                      {
                        fprintf (stderr, "%s: warning: the defaults handler "
                                 "for event '%s' is never used: every other "
                                 "state defines it\n",
                                 dialog_name, TrueName (event-> name));
                        findings++;
                      }
                  }
    if (calls && !returns)
      {
        fprintf (stderr, "%s: warning: Dialog-Call is used but Dialog-Return "
                         "never is\n", dialog_name);
        findings++;
      }
    if (returns && !calls)
      {
        fprintf (stderr, "%s: warning: Dialog-Return is used but Dialog-Call "
                         "never is\n", dialog_name);
        findings++;
      }
    return (findings);
}
