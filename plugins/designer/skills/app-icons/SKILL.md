---
name: app-icons
description: Use in a designer session once the user has chosen a design, to turn it into app icons for Tauri, Electron, Windows, Android, Apple or the web. Each platform's rules, the glyph-plus-background composer, the export and its checker.
---

# App icons

One finished picture cannot serve every platform: each one masks, pads and sizes its icon its own way. So an icon is two pieces, a glyph and a background, and the composer places them on each platform's canvas.

## Method

1. **Split.** Make the chosen design a glyph SVG: the mark alone, no plate, on a square `viewBox`, with its essential content inside the circle inscribed in that `viewBox`. The composer fits that circle to each platform's safe zone. The background is a hex colour from the brand file, `none`, or a background SVG drawn full bleed. A dark glyph needs a light background to survive on dark screens, and the reverse. Done when the glyph's review sheet (`sheet.py`) reads at 16 px.
2. **Small glyph.** When the sheet's 16 and 32 px renders turn to mush (merged details, vanished lines, filled-in gaps), draw a small glyph beside it, `<name>-small.svg`: the same silhouette and colours, fewer and thicker parts, its key edges on whole pixels at 16 px (multiples of a sixteenth of the `viewBox`). The export draws every size of 32 px or less from it.
3. **Compose and look.** Compose each variant the user's targets use (the table below), build a review sheet of each composed SVG with `sheet.py`, read it, and show it to the user.
4. **Export.** Run `export.py` into `design/export/` for every target. It writes each platform's set, checks it, and prints the path of every file it wrote. When the check fails, it prints each problem: fix the glyph and run it again. Done when it exits 0.
5. **Hand over.** List every path the export printed, then tell the user how each set goes into the app, from that platform's reference. Copy files into the app only after their yes.

## Platforms

Read the reference of each platform the user ships to before you export.

| Platform | Variants | Reference |
|---|---|---|
| Tauri 2 | `plate` | `platforms/tauri.md` |
| Electron | `plate` | `platforms/electron.md` |
| Windows | `plate` | `platforms/windows.md` |
| Android (adaptive) | `adaptive`, `plate`, `full` | `platforms/android.md` |
| Apple (iOS, macOS) | `full` | `platforms/apple.md` |
| Web and PWA | `plate`, `full`, `maskable` | `platforms/web.md` |

The variants, on a 1024 canvas:
- `plate`: the background as a rounded plate on the macOS grid (100 to 924, corner radius 184); the safe zone is a centred circle of radius 400.
- `full`: the background full bleed, for a platform that masks the icon itself; the same circle.
- `adaptive`: Android's 108 dp layer, with the safe zone a 66 dp circle.
- `maskable`: the web's maskable icon, with the safe zone a circle of radius 40%.

## Scripts

In this skill's `scripts/` folder. They render with resvg and pack `.ico` files with ImageMagick; a script that exits 3 names its missing tool on stderr, and the installer that installs it on this PC: tell the user both.
- `python "<this skill's folder>/scripts/compose.py" "<glyph.svg>" "<background>" <variant> "<out.svg>"` writes one variant's composed SVG: the group `background`, then the group `glyph`.
- `python "<this skill's folder>/scripts/export.py" "<glyph.svg>" "<background>" "design/export" <platform> ... [--small "<glyph-small.svg>"]` writes each platform's set into `design/export/<platform>/`, its composed SVGs in `source/`, checks each set, and prints every path. A platform is `windows`, `tauri`, `electron`, `android`, `apple` or `web`; `all` exports the six.
- `python "<this skill's folder>/scripts/check.py" <platform> "design/export/<platform>"` checks a set again after you change it by hand: every file there at its sizes, each `.ico` with its layers in order, the opaque files opaque, and every SVG free of `<text>`, filters, `<image>`, `<style>`, scripts and animation, with its glyph inside the variant's safe zone. It prints each problem and exits 1, or prints a pass line.
- The review sheet is the loop's `sheet.py`: `python "<the designer:loop skill's folder>/scripts/sheet.py" "<composed.svg>"`.

## Hard rules

- Show the user an export's paths only after its check passed: a set that fails its check never reaches a build.
- Copy into an app's own folders (`src-tauri/icons/`, `build/`, `res/`, `public/`) only after the user's yes for that copy; the export itself writes only under `design/export/`.
