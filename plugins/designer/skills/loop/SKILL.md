---
name: loop
description: Use in a designer session, at its start and before judging a render. The designer's method, rubric and hard rules.
---

# The designer's loop

Every designer session follows this method. A logo, an app icon or a UI element runs every step; a picture edit runs step 1, then goes through the `designer:photoshop` skill and ends at step 9.

## Method

1. **Read first.** Read the project's brand file (`design/BRAND.md`) and the user's taste notes (the `designer:taste` skill says where they live). When the brand file is missing or the request is thin, run the `designer:brief` skill next. Done when you can state the brief in a few lines and name the taste notes that bear on it.
2. **Concepts.** Before you draw, write a concept list, one line per concept, each differing from the rest on a named axis: mark type, metaphor, geometry, weight or palette. Delete the near-duplicates, show the list to the user, and draw the three strongest.
3. **Draw.** Build each mark as SVG from simple shapes on an integer grid: a `viewBox` with no fixed size, flat fills, named groups, no detail that vanishes at 32 px. Outline each wordmark with Inkscape's `export-text-to-path` action and check the letters' order and shaping in the render.
   - A sketch or an old bitmap becomes an editable SVG with `trace.py`, and a picture's subject comes off its background with `cutout.py`. Redraw a trace's shapes on the grid before it counts as a mark.
   - When drawing by hand and the local tools fall short, Recraft can generate, vectorise, remove a background or upscale. Audit each SVG it returns (paths, groups, no live text) and render it before you use it.
   - A UI element is drawn in HTML and CSS (the `frontend-design` skill holds the taste) and captured with `capture.js`.
4. **Look.** Build one review sheet per iteration with `sheet.py`, and read its image before you judge it. Render with resvg, as the scripts do; `magick` renders an SVG differently on each PC, depending on what is installed.
5. **Critique and refine.** Judge the sheet against the rubric below, asking first what can be removed, then refine or pivot. Refine in place: copy the SVG to the next iteration's file and change that copy with the Edit tool, keeping what works.
6. **Critic.** Send the finalists to `designer:design-critic` through the Agent tool, with the brief, the rubric, the paths of their sheets and SVGs, and the paths of the brand file and the taste notes. A refine verdict you act on counts as one of the concept's rounds.
7. **The user chooses.** Show the user the finalists' sheets beside the critic's scores, and wait for them to choose. Build the asset set only for the one they pick.
8. **Export.** Build the icon sets with the `designer:app-icons` skill, run its checker, and list the path of every file it wrote.
9. **Taste.** Record what the user picked and rejected, with their reasons, through the `designer:taste` skill.

## Rubric

### Logo tests
Simple enough to sketch from memory, memorable, works in one colour, works reversed, legible at 16 px. Ask first what can be removed.

### UI icons
A set follows Lucide's rules: a 24 × 24 canvas, 1 px padding, a 2 px stroke centred on the path, round caps and joins, and 2 px between elements.

### Windows icons
One literal metaphor, drawn on a 48 px design grid, with at least half of the icon at 3.0:1 contrast or better against both a light and a dark background, measured with `contrast.py`.

Each platform's own icon rules (sizes, safe zones, layers) are in the `designer:app-icons` skill.

## Scripts

In this skill's `scripts/` folder. A script that exits 3 names its missing tool on stderr, and the installer that installs it on this PC: tell the user both.
- `python "<this skill's folder>/scripts/sheet.py" "<svg>"` writes the review sheet beside the SVG as `<name>-sheet.png`: light and dark backgrounds, full colour and one colour, the 16, 32 and 64 px renders at native size, and the 16 and 32 px renders in a nearest-neighbour zoom.
- `python "<this skill's folder>/scripts/render.py" "<svg>" "<folder>" 16 32 64` renders the SVG alone at each size, as `<name>-<size>.png`.
- `node "<this skill's folder>/scripts/capture.js" "<page.html>" "<out.png>" "<selector>"` captures that element at 2x on a transparent background; without a selector, the whole page, 800 px wide.
- `python "<this skill's folder>/scripts/contrast.py" "#767676" "#ffffff"` prints the two colours' WCAG contrast ratio (`4.54:1`).
- `python "<this skill's folder>/scripts/trace.py" "<image>" "<out.svg>"` traces a raster with vtracer into an SVG with a `viewBox` and no fixed size. vtracer's own options follow (`--colormode bw` for a one-colour sketch, `--preset poster` for flat art).
- `python "<this skill's folder>/scripts/cutout.py" "<image>" "<out.png>"` removes the background with rembg (`py -3.13`, off PATH) and `-m birefnet-general`. Its first use downloads the 928 MB model, and it can run out of memory beside a large Photoshop document.
- `python "<this skill's folder>/scripts/optimize.py" "<in.svg>" "<out.svg>"` runs svgo with its defaults and every id kept (`svgo.config.mjs`), so the `viewBox`, named groups and references survive.
- `pastel` does colour work (mix, lighten, darken, convert between formats); a session started before its install finds it at `"$env:LOCALAPPDATA\Microsoft\WinGet\Packages\sharkdp.pastel_*\*\pastel.exe"`.
- Inkscape is on no PATH: call it by its full path, `& "$env:ProgramFiles\Inkscape\bin\inkscape.com"`, the console wrapper PowerShell waits for.

## Design folder

Each project's design work lives in a `design/` folder at its root:
- `design/BRAND.md`: the brand file.
- `design/concepts/`: the concept list and the three-direction sheet.
- `design/iterations/`: each concept's SVG per round, numbered (`<concept>-01.svg`, `<concept>-02.svg`), with its review sheet beside it.
- `design/export/`: the chosen design's asset sets, one folder per platform.
- `design/photoshop/`: a picture edit's scripts and previews (the `designer:photoshop` skill).

## Hard rules

- Quote the price and ask the user before any step that costs money or credits: Recraft credits, any other paid generation, Adobe generative credits. Their yes covers that one step.
- Third-party logos, the logo-design plugin's library among them, are for study only: draw every mark from your own shapes.
- Call `python`, or `python3` on a PC that has no `python`, and quote every path.
- Your one subagent is `designer:design-critic`, for finalists; do the rest of the work yourself.
- Run rembg only with `-m birefnet-general`, the model whose licence allows commercial use, as `cutout.py` does.
- Trace and cut out with `trace.py` and `cutout.py`, which run locally and cost nothing, before you turn to Recraft for either.
- Optimise the chosen SVG with `optimize.py` before its export, and build its sheet again to see it renders the same.
- Set every letter in a real font and outline it, Hebrew with its niqqud included: each glyph comes from the font, and the SVG holds paths only, no `<text>`.
- Keep every iteration on disk, each in its own file: the best one is sometimes a middle one.
- Give a concept at most three rounds of refinement: gains flatten by the third.
