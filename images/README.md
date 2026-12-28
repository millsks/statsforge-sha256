# Images

The Statsforge logo: an anvil whose body is a bell curve, with a bar chart being shaped on top.

![Every version of the logo, on light and dark backgrounds](statsforge-logo-preview.png)

| Version | Use it for | Files |
| --- | --- | --- |
| Logo | Light backgrounds | [SVG](svg/statsforge-logo.svg), [PNG](png/statsforge-logo.png), [JPEG](jpeg/statsforge-logo.jpg) |
| Logo, dark | Dark backgrounds | [SVG](svg/statsforge-logo-dark.svg), [PNG](png/statsforge-logo-dark.png), [JPEG](jpeg/statsforge-logo-dark.jpg) |
| Mark | Where the name is already nearby, on light | [SVG](svg/statsforge-mark.svg), [PNG](png/statsforge-mark.png), [JPEG](jpeg/statsforge-mark.jpg) |
| Mark, dark | The same, on dark | [SVG](svg/statsforge-mark-dark.svg), [PNG](png/statsforge-mark-dark.png), [JPEG](jpeg/statsforge-mark-dark.jpg) |
| Icon | Browser tabs, app tiles and profile pictures | [SVG](svg/statsforge-icon.svg), [PNG](png/statsforge-icon.png), [JPEG](jpeg/statsforge-icon.jpg) |
| Mark, black | One-color printing | [SVG](svg/statsforge-mark-black.svg), [PNG](png/statsforge-mark-black.png), [JPEG](jpeg/statsforge-mark-black.jpg) |
| Mark, white | One color, on dark or photos | [SVG](svg/statsforge-mark-white.svg), [PNG](png/statsforge-mark-white.png), [JPEG](jpeg/statsforge-mark-white.jpg) |

## Which format

- **SVG** first. It stays sharp at any size, and needs no fonts installed.
- **PNG** where SVG isn't accepted. The background is transparent.
- **JPEG** only where nothing else works. It can't be transparent, so each one has a solid background.

## Colors

| Part | Light | Dark | Icon |
| --- | --- | --- | --- |
| Anvil | `#2A6080` | `#92C5E2` | `#FFFFFF` |
| Bars | `#E0B653` | `#EBCB7C` | `#EBCB7C` |
| Name | `#1C2830` | `#EDF0EE` | |
| Background | | | `#1F3440` |

The bars are a little deeper on light backgrounds than the usual straw, so they stand out on white. The [infographics guide](../docs/infographics/README.md#colors) has the full palette.

## Using it

- Leave clear space around the logo, at least the width of one bar.
- Don't stretch it, recolor it or add effects.
- Below about 24 pixels tall, use the mark or the icon without the name.

The SVG files are the originals. When one changes, export its PNG and JPEG again. The name is drawn from Sofia Sans Condensed, which is under the SIL Open Font License.

## In the application

The application still shows Jupyter's logo. [Issue 66](https://github.com/millsks/statsforge/issues/66) will change it to this design:

- **In a notebook:** the anvil mark, in the top-left corner
- **Everywhere else:** the full logo, including the loading, sign-in and team pages

![Mockup of the logo in a notebook, on the loading screen and on the team page](mockups/application.png)
