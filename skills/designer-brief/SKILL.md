---
name: designer-brief
description: Use in a designer session when the project has no brand file or the request is thin, before the first concept. The repo scan, the strategy questions, the three-direction sheet and the brand file template.
---

# The designer's brief

The user knows what a project is for, and knows what they like when they see it; putting art into words is what they find hard. So you find the facts in the repo yourself, ask the user about intent, and read their taste from how they react to directions you compose. The brief ends in the project's brand file, `design/BRAND.md`, which every later session reads first.

When the brand file exists, read it and run only the steps whose sections it leaves empty. A brand file with a chosen direction skips steps 3 and 4, unless the user asks for a new direction.

## Method

1. **Scan.** Read the repo before you ask anything:
   - what it is: the README and the manifests (`package.json`, `src-tauri/tauri.conf.json`, `Cargo.toml`, `build.gradle.kts`, `AndroidManifest.xml`, `Info.plist`). The platforms they target are the icon sets the export will build;
   - the art it has: icon and image folders (`src-tauri/icons/`, `build/`, `public/`, `res/mipmap-*/`, `Assets.xcassets/`) and every logo, `.svg` or `.ico` file;
   - its colours and type: CSS custom properties, a Tailwind config, a Compose theme (`Color.kt`, `Theme.kt`), `colors.xml`, `@font-face` rules;
   - its languages: the UI's strings and locale files. Hebrew among them means a Hebrew wordmark.

   Done when you can write the brand file's `## Facts` section from what you read: the name, what it does in one line, its platforms, its languages, and the colours, fonts and art it already has.
2. **Questions.** Ask the strategy questions the scan and the brand file leave open: the audience, the problem the project solves for them, the five adjectives it should feel like, and the competitors or neighbouring apps it will sit beside.
   - Build each question's options from the scan and the taste notes. The likeliest comes first, its label ending "(Recommended)"; the dialog's own "Other" takes the user's own words. For the adjectives, offer sets of five.
   - Each question stands alone, since the dialog may be all the user sees: name the project, and say what the answer decides.
   - Put up to four questions in a dialog, dialogs back to back until every open question is asked.

   Done when each of the four has an answer, in the user's own words wherever they gave them.
3. **Directions.** Compose one sheet that shows the brief at three levels of energy, side by side: restrained, medium and bold.
   - Each direction is a panel: a two-word name and one line on its feel; a palette of three to five swatches with their hex values; the project's name set in the direction's font; and its shape language (corners, weight, geometry) as a few flat shapes, one of them on an app-icon tile at 64 px, light and dark.
   - A direction sets palette, type and shape language and holds no mark: the marks are the concepts the `designer-loop` method draws after the brief.
   - Set each name in a font you can later outline into a wordmark: installed on this PC (`C:\Windows\Fonts` or `%LOCALAPPDATA%\Microsoft\Windows\Fonts`), under a licence that allows a logo, such as the SIL Open Font License, and with Hebrew glyphs when the project has Hebrew.
   - Build the sheet as one HTML page with its own background, `design/concepts/directions.html`, and capture it to `design/concepts/directions.png` with the `designer-loop` skill's `capture.js`, giving no selector. Read the image and fix what reads wrong, then open it for the user with `Invoke-Item`.

   Done when you have read the final image and it is open for the user.
4. **Reactions.** Ask how the sheet lands: which direction is closest overall, then, for each of palette, type and shape, which direction's the user wants and which they reject. Each option names its direction and what that panel showed ("Bold: coral and ink, a heavy geometric sans"), so the dialog stands alone beside the sheet. When no direction comes close, compose one more sheet that moves from these reactions, and ask again.

   Done when the overall pick and each of the three axes is a "this, not that" pair.
5. **Brand file.** Copy `brand-template.md` from this skill's folder to `design/BRAND.md`, or fill the brand file that is there, following the comment under each heading. Measure each colour pair's contrast with the `designer-loop` skill's `contrast.py`. A reaction that speaks to the user's taste beyond this project goes to the taste notes as well, through the `designer-taste` skill.

   Done when every section except `## Logo usage`, which waits for the mark the user picks, holds the project's content in place of its comment.

## Hard rules

- Scan the repo before your first question: a fact it holds is yours to find. Ask the user every question through the AskUserQuestion tool.
- Ask about looks only through a rendered three-direction sheet, restrained, medium and bold, composed from the strategy answers, that the user reacts to.
- Save every reaction to the brand file's `## Reactions` section, dated, as a "this, not that" pair in the user's words, before the first concept.
