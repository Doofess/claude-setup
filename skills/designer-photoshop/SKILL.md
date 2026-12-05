---
name: designer-photoshop
description: Use in a designer session for a picture edit, a preview or a PNG export through Photoshop, and before a step that spends Adobe generative credits.
---

# Photoshop

Picture edits go through Photoshop's COM interface, driven by `photoshop.ps1` in this skill's `scripts/` folder. It finds the newest installed Photoshop by itself and runs one script per call, so a stuck call costs that call, never the session.

## Commands

Run each from the PowerShell tool, every path quoted in full:
- `pwsh -NoProfile -File "<this skill's folder>/scripts/photoshop.ps1" find` prints the newest Photoshop's ProgID, version and exe, starting nothing.
- `... photoshop.ps1 preview "<source>" "<out>.jpg" [long edge px, default 800]` saves a small JPEG from a merged duplicate. Read it after every step, so you judge the picture rather than your own account of it.
- `... photoshop.ps1 export "<source>" "<folder>" 1024,512,180 ["<base name>"]` writes a PNG-24 with real alpha at each long edge, as `<base name>-<px>.png`, each from its own duplicate.
- `... photoshop.ps1 run "<script>.jsx" ["<argument>" ...]` runs an edit script of yours (below) and prints what it returns.

Each prints the script's JSON. Its exit code says what happened:
- 0: done.
- 1: the script failed; the JSON's `error` and `line` say where.
- 2: a usage error or a refused path, before Photoshop is touched.
- 3: no Photoshop on this PC. Tell the user that edits through Photoshop need the PC that has it, and offer what this PC does meanwhile: a cut-out with the loop's `cutout.py` (rembg), or a resize or format change with ImageMagick (`magick`).
- 4: Photoshop gave no answer within `-TimeoutSec` (default 300), most often because a dialog is open. The message lists Photoshop's open windows: ask the user to close the one it names, then run the step again.

The first call of a session starts Photoshop, which takes up to half a minute and takes focus: tell the user before you make it.

## Edit scripts

A step the commands lack (a crop, an adjustment, a mask) is an ExtendScript `.jsx` you write in the project's `design/photoshop/` folder, beside a copy of this skill's `lib.jsxinc`. `preview.jsx` is the model to copy.
- Start with `#include "lib.jsxinc"`, then `var A = arguments;` at the top: inside a function, `arguments` is that function's own.
- Wrap the work in `runJob(<result path or ''>, function () { ... return { ... }; })`. It sets `displayDialogs` to NO for the run, catches errors, and returns `{ok, result}` or `{ok, error, line}` as JSON.
- Pass each path as an argument, never inside the script's text, and pass every argument the script reads: reading past the end of `arguments` throws (Error 41).
- Reach the source through the lib: `withSource(<path>, function (src) { ... })` gives you the document in pixel units (the user's open copy when they have it open), and `withDuplicate(src, <name>, <merged>, function (dup) { ... })` a duplicate it closes unsaved after. Do the work on `dup` and save it with `saveAs(<new file>, <options>, true)` (as a copy) or `exportDocument`.
- ExtendScript is ES3: build JSON with the lib's `toJson`, and write a regex that would hold a quote or a backslash as a character loop instead (the lib's `quoteStr` shows how), since such a literal breaks the parser.
- To learn a step's script code, ask the user to install Adobe's ScriptingListener plug-in, do the step by hand once, and give you the code it logs.

## Credit costs

- Free: every command and edit script above. They run on the user's own Photoshop licence.
- Adobe generative credits: Generative Fill, Generative Expand and every other feature Photoshop marks as generative. The price per use depends on the user's plan and the feature, so ask the user for it when you cannot read it. A script reaches these features only through undocumented descriptors, unproven here, so offer the user the step by hand in Photoshop as well.
- Where a free route reaches the same result (an edit script, a local tool), offer it beside the price.

## Hard rules

- Work on a duplicate and write every output under a new name, so a source file stays as the user left it; the wrapper refuses an output path that is its source.
- Quote the price and ask the user before any step that spends Adobe generative credits. Their yes covers that one step.
- Reach Photoshop only through `photoshop.ps1` and the scripts it runs. It holds the proven COM layer: the newest versioned ProgID, late binding (the type library can be unregistered), arguments as a fresh object array, and a timeout on each call.
