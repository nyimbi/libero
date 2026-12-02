<DATA>
declare const process: { env: Record<string, string | undefined> };
let lr_script: number[] = [];
<END>
<Initialise-The-Program>
  lr_script = (process.env.LR_SCRIPT ?? "").split(",").filter((x) => x !== "").map(Number);
  if (process.env.LR_INIT) lr.st.the_next_event = Number(process.env.LR_INIT);
<END>
<Get-External-Event>
  lr.st.the_next_event = lr_script.length > 0 ? (lr_script.shift() as number) : lr.terminate_event;
<END>
