# Windows

The set, in `design/export/windows/`, from the `plate` variant:
- `icon.ico`, layers 16, 20, 24, 32, 40, 48, 64 and 256 px: Windows' minimum (16, 24, 32, 48 and 256) plus the 125% and 150% steps of the small sizes. ImageMagick stores the layers under 256 px as bitmaps, which installers such as NSIS need.

Windows draws no mask over an icon, so the background is optional: with `none`, the glyph stands alone on a transparent canvas, still inside the safe zone's circle. The rubric's Windows rules (one literal metaphor, a 48 px grid, half the icon at 3.0:1 against light and dark) are in the `designer-loop` skill.

Into the app, after the user's yes: the app's resource file or build config names the `.ico`. A Tauri or Electron app takes its Windows icon from those platforms' sets instead.
