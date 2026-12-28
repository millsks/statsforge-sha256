# Scan SAS programs

Before moving away from SAS, find out what your programs use. The scanner reads a folder of `.sas` files and reports their PROCs, DATA step features, macros, formats, connections and outputs, and how hard each program looks to convert.

It only reads the files. It never runs them, changes them or sends anything over the network.

## Run it

[Set up Statsforge](../../README.md#run-it) first. You don't need to start it. Then, from the repository:

```
pixi run statsforge scan examples/sas-programs --report scan.md
```

Replace `examples/sas-programs` with your own folder. Folders inside it are included.

| Report name | What you get |
| --- | --- |
| Ends in `.md` | The full report |
| Ends in `.csv` | One row for each program, to sort and filter in a spreadsheet |
| No `--report` | A short summary on the screen |

## What the effort means

The hardest thing a program uses sets its effort. The report lists every reason.

| Effort | Examples |
| --- | --- |
| Easy | PROC SORT, MEANS, FREQ, PRINT and SQL, and simple DATA steps |
| Moderate | Match-merges, LAG, RETAIN, arrays, macros, statistical models, formatted reports and database connections |
| Hard | CALL EXECUTE, shell commands, PROC IML, FCMP, DS2 and TEMPLATE |

A PROC that the scanner doesn't know counts as moderate. The effort helps you plan and choose a first program. It isn't a time estimate: a long program made of easy steps can still take a while.

## Before you share a report

A report contains the names of program files and their folders, PROCs, macros and formats. It doesn't contain data values, comments, titles, passwords, server names or file locations from inside the programs. File and macro names can still say something about your business, so read the report first.

If the scanner thinks a program contains a password, it gives the file and line, but not the password. Move those passwords out of the code. It can miss some and flag things that aren't passwords.

## What it can't see

- **Enterprise Guide projects.** Programs inside `.egp` files aren't read. The report says how many it found. Export the programs first.
- **Macros stored elsewhere.** The report lists macros that programs call but the folder doesn't define. Add their folder and scan again.
- **Code that builds code.** Steps made by macros or CALL EXECUTE are counted as they're written, not as many times as they run.
- **Whether anyone still uses a program.** Ask, or check the scheduler's history.
