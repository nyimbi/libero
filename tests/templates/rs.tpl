<DATA>
    pub script: Vec<i32>,
<END>
<Initialise-The-Program>
    lr.ctx.script = std::env::var("LR_SCRIPT").unwrap_or_default().split(',')
        .filter_map(|x| x.parse().ok()).collect();
    if let Ok(v) = std::env::var("LR_INIT") {
        lr.the_next_event = v.parse().unwrap();
    }
<END>
<Get-External-Event>
    lr.the_next_event = if lr.ctx.script.is_empty() {
        lr::terminate_event
    } else {
        lr.ctx.script.remove(0)
    };
<END>
