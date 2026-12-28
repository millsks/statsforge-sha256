Source demos/terminal/look.tape
Set Height 460
Type "pixi run setup" Sleep 500ms Enter
Wait+Screen /Ready. Start everything/
Sleep 2s
Type "clear" Enter
Type "pixi run dev 2>&1 | grep '\[statsforge\]'  # hides logs" Sleep 500ms Enter
Wait+Screen /Ready at/
Sleep 5s
Ctrl+C
Sleep 4s
