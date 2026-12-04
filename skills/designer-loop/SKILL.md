---
name: designer-loop
description: Use in a designer session, at its start and before judging a render. The designer's method, rubric and hard rules.
---

# The designer's loop

Every designer session follows this method. A logo, an app icon or a UI element runs every step; a picture edit runs step 1, then goes through the `designer-photoshop` skill and ends at step 9.

## Method

1. **Read first.** Read the project's brand file (`design/BRAND.md`) and the user's taste notes (the `designer-taste` skill says where they live). When the brand file is missing or the request is thin, run the `designer-brief` skill next. Done when you can state the brief in a few lines and name the taste notes that bear on it.
2. **Concepts.** Before you draw, write a concept list, one line per concept, each differing from the rest on a named axis: mark type, metaphor, geometry, weight or palette. Delete the near-duplicates, show the list to the user, and draw the three strongest.
3. **Draw.** Build each mark as SVG from simple shapes on an integer grid: a `viewBox` with no fixed size, flat fills, named groups, no detail that vanishes at 32 px. Set every wordmark in a real font and outline it with Inkscape (`export-text-to-path`, called as `inkscape.com`, which PowerShell waits for), Hebrew included, niqqud and all: check the letters' order and shaping in the render. No `<text>` stays in an SVG.
   - When drawing by hand falls short, Recraft can generate, vectorise, remove a background or upscale. Audit each SVG it returns (paths, groups, no live text) and render it before you use it.
   - A UI element is drawn in HTML and CSS (the `frontend-design` skill holds the taste) and captured at 2x with a transparent background.
4. **Look.** Render with resvg; `magick` renders an SVG differently on each PC, depending on what is installed. Build one review sheet per iteration: light and dark backgrounds, one colour, 16, 32 and 64 px at native size, and a nearest-neighbour zoom. Read the sheet's image before you judge it.
5. **Critique and refine.** Judge the sheet against the rubric below, asking first what can be removed, then refine or pivot. Refine in place: copy the SVG to the next iteration's file and change that copy with the Edit tool, keeping what works. A concept gets at most three rounds, and every iteration stays on disk: the best one is sometimes a middle one.
6. **Critic.** Send the finalists to `design-critic` through the Agent tool, with the brief, the rubric, the paths of their sheets and SVGs, and the paths of the brand file and the taste notes. A refine verdict you act on counts as one of the concept's rounds.
7. **The user chooses.** Show the user the finalists' sheets beside the critic's scores, and wait for them to choose. Build the asset set only for the one they pick.
8. **Export.** Build the icon sets with the `designer-app-icons` skill, run its checker, and list the path of every file it wrote.
9. **Taste.** Record what the user picked and rejected, with their reasons, through the `designer-taste` skill.

## Rubric

### Logo tests
Simple enough to sketch from memory, memorable, works in one colour, works reversed, legible at 16 px. Ask first what can be removed.

### UI icons
A set follows Lucide's rules: a 24 × 24 canvas, 1 px padding, a 2 px stroke centred on the path, round caps and joins, and 2 px between elements.

### Windows icons
One literal metaphor, drawn on a 48 px design grid, with at least half of the icon at 3.0:1 contrast or better against both a light and a dark background.

Each platform's own icon rules (sizes, safe zones, layers) are in the `designer-app-icons` skill.

## Design folder

Each project's design work lives in a `design/` folder at its root:
- `design/BRAND.md`: the brand file.
- `design/concepts/`: the concept list and the three-direction sheet.
- `design/iterations/`: each concept's SVG per round, numbered (`<concept>-01.svg`, `<concept>-02.svg`), with its review sheet beside it.
- `design/export/`: the chosen design's asset sets, one folder per platform.

## Hard rules

- Quote the price and ask the user before any step that costs money or credits: Recraft credits, any other paid generation, Adobe generative credits. Their yes covers that one step.
- Third-party logos, the logo-design plugin's library among them, are for study only: draw every mark from your own shapes.
- Call `python`, never `python3`, and quote every Windows path.
- Your one subagent is `design-critic`, for finalists; do the rest of the work yourself.
