# Infographics

Pages that explain Statsforge to people who won't read the architecture. Each one is a single HTML file.

## Meet Statsforge

[![The top of the page: what Statsforge is, and which of its 28 parts are built](meet-statsforge.png)](meet-statsforge.html)

What Statsforge is, how it stands in for SAS, who it's for, and what is built or planned. People can switch between today and the full platform, and pick a made-up person to see which data they can reach.

**To view it:** GitHub shows HTML files as code, so download [`meet-statsforge.html`](meet-statsforge.html), or clone the repository, and open the file in a browser. It loads its typefaces from Google Fonts and falls back to standard ones offline.

## Keep it current

- When a part is finished, change its stage in the list near the end of the file: `0` is built, `1` is next and `2` is planned. The count updates by itself.
- Update the "SAS to Statsforge" table in the same pull request.
- Check the six-month roadmap each month. Its steps, dates and tasks are in the list named `T`. The dates are a proposal, so change them when the plan changes.
- Replace `meet-statsforge.png` if the top of the page changes.
- Mark something as built only when it works, and keep the note that says where it has been tested.
- Use only made-up people, teams and data.

## Colors

The palette is called Tempered Steel, after the colors steel turns as it is tempered.

| Color | Light mode | Dark mode | Used for |
| --- | --- | --- | --- |
| Steel blue | `#2A6080` | `#357299` | The main color, and anything built |
| Straw | `#EBCB7C` | `#EBCB7C` | Next, partly done or takes work |
| Plum | `#74466C` | `#DCAED3` | Links, and data a person can open |
| Deep iron | `#1F3440` | `#0C1114` | The top bar |
| Ink | `#1C2830` | `#EDF0EE` | Text |
| Stone | `#F5F4F0` | `#1A2227` | Background bands |
