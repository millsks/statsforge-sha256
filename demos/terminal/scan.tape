Source demos/terminal/look.tape
Type "ls examples/sas-programs" Sleep 300ms Enter
Sleep 2s
Type "pixi run statsforge scan examples/sas-programs --report .dev/scan.csv" Sleep 500ms Enter
Wait+Screen /Report saved/
Sleep 5s
Type "clear" Enter
Type "cut -d, -f1,3 .dev/scan.csv" Sleep 500ms Enter
Wait+Screen /08_nightly_load.sas,Hard/
Sleep 5s
