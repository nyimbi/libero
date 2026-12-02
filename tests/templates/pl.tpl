<DATA>
my @lr_script = split /,/, (defined $ENV{LR_SCRIPT}? $ENV{LR_SCRIPT}: "");
<END>
<Initialise-The-Program>
    $the_next_event = $ENV{LR_INIT} if defined $ENV{LR_INIT} && $ENV{LR_INIT} ne "";
<END>
<Get-External-Event>
    $the_next_event = @lr_script? shift @lr_script: $terminate_event;
<END>
