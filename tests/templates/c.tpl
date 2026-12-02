<DATA>
static int lr_script [1024], lr_count = 0, lr_pos = 0;
int my_funct (char *p_some_param);
int main (void) { my_funct (""); fflush (stdout); return 0; }
<END>
<Initialise-The-Program>
    {
        char *s = getenv ("LR_SCRIPT");
        while (s && *s)
          {
            char *end;
            long v = strtol (s, &end, 10);
            if (end == s)
                break;
            if (lr_count < 1024)
                lr_script [lr_count++] = (int) v;
            s = (*end == ',')? end + 1: end;
          }
        if (getenv ("LR_INIT") && *getenv ("LR_INIT"))
            the_next_event = atoi (getenv ("LR_INIT"));
    }
<END>
<Get-External-Event>
    the_next_event = (lr_pos < lr_count)? lr_script [lr_pos++]: terminate_event;
<END>
