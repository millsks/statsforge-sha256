Source demos/terminal/look.tape
Hide
Type "pixi run python -q -i demos/totals.py" Enter
Wait+Screen />>>/
Type "import os; _ = os.system('clear')" Enter
Sleep 1s
Show
Type "# Made-up numbers stand in for a SAS result here" Enter
Type "totals" Sleep 300ms Enter
Sleep 2s
Type "result = compare(totals, 'sas_totals.xpt', key='REGION')" Sleep 500ms Enter
Type "result" Enter
Wait+Screen /percentiles differently/
Sleep 6s
Type "result.report('totals-check.html')" Enter
Sleep 3s
