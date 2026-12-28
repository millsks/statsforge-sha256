# Demos

Short recordings of Statsforge running on one computer. All people, teams and data are made up.

## Sign in and choose a team

![Cam signs in, chooses the Fraud Analytics team, and opens a notebook that lists only that team's libraries](sign-in.gif)

Cam is on two teams. Each session belongs to one of them, so their data never mixes. A company's own sign-in system decides who is on which team. See [Entitlements](../guides/entitlements.md).

## Use your team's data

![Ana reads a SAS file and a database table by name, runs SQL on the result, and saves one row for her team](use-data.gif)

Ana opens SAS files and database tables by name. She never needs a database password. See [Read SAS files](../guides/read-sas-files.md).

## Read-only access

![Fay reads and analyzes the same tables, but saving is refused with the message "You can read this library but not change it"](read-only.gif)

Fay is on the same team, but can only read. The data gateway refuses the save, so changing the notebook's code doesn't help.

## Add your own packages

![Ben makes a project with the cowsay package, opens its notebook, and uses the package](add-packages.gif)

A project adds packages that aren't in the pack, from the sources that an administrator chose. Installing takes a few minutes the first time, and is shortened here. See [Projects](../guides/projects.md).

## Scan SAS programs

![A scan of nine SAS programs finds four easy, three moderate and two hard to convert, then lists each one](scan.gif)

The scanner reads SAS programs without running them. It shows what they use, and how hard each looks to convert. See [Scan SAS programs](../guides/scan-sas-programs.md).

## Compare results with SAS

![A comparison finds that four percentiles differ, says that SAS and pandas work them out differently, and saves a report](compare.gif)

This checks a table against a SAS result and suggests why values differ. The numbers here only stand in for a SAS result. See [Compare results with SAS](../guides/compare-with-sas.md).

## Start it on your computer

![pixi run setup prepares a copy, then pixi run dev starts everything and prints the address to open](start.gif)

Two commands set up and start everything. The first setup downloads the software, which takes longer than shown. See [Development](../guides/development.md).

## Record them again

Every recording comes from a script, so nobody films by hand. You need Google Chrome or Chromium.

```
pixi run reset
pixi run -e demos record
```

`reset` deletes your local data, because the recordings start from a clean copy. To make only some of them, add their names, such as `pixi run -e demos record scan compare`.

| Kind | Script | Tool |
| --- | --- | --- |
| Terminal | `demos/terminal/*.tape` | [VHS](https://github.com/charmbracelet/vhs) |
| Browser | `demos/browser.py` | [Playwright](https://playwright.dev/python/), taking a picture after each step |

- **Each script checks what it shows.** If a step stops working, the recording fails, and so does CI.
- **Record again only when something visible changes.** Git keeps every old version of these files, so frequent changes make the repository larger.
- **Keep each one under a minute and 1 MB**, with captions, and describe it above for people who can't see it.
