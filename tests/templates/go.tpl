<DATA>
import (
	"os"
	"strconv"
	"strings"
)

var lr_script []int
<END>
<Initialise-The-Program>
	for _, f := range strings.Split(os.Getenv("LR_SCRIPT"), ",") {
		if n, err := strconv.Atoi(f); err == nil {
			lr_script = append(lr_script, n)
		}
	}
	if v, err := strconv.Atoi(os.Getenv("LR_INIT")); err == nil {
		the_next_event = v
	}
<END>
<Get-External-Event>
	if len(lr_script) > 0 {
		the_next_event = lr_script[0]
		lr_script = lr_script[1:]
	} else {
		the_next_event = terminate_event
	}
<END>
