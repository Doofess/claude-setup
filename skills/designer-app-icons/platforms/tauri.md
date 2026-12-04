# Tauri 2

The set, in `design/export/tauri/`, from the `plate` variant:
- `app-icon.png`, 1024 px: the input of Tauri's own icon command.
- `32x32.png`, `128x128.png`, `128x128@2x.png` (256 px) and `icon.png` (512 px).
- `icon.ico`, layers 32, 16, 24, 48, 64 and 256 px. The 32 px layer comes first: Tauri shows the first layer in development.

Into the app, after the user's yes:
- Windows and Linux: copy `32x32.png`, `128x128.png`, `128x128@2x.png`, `icon.png` and `icon.ico` into `src-tauri/icons/`, the files `tauri.conf.json`'s `bundle.icon` lists by default.
- macOS and mobile need `icon.icns` and the Android and iOS sets as well. In the app's folder, `npx tauri icon design/export/tauri/app-icon.png` writes the whole set into `src-tauri/icons/`, every size drawn from the 1024 px picture. Then copy the five files above back over its renders, so they keep the small glyph and the 32 px first layer. Its other small sizes (the `.icns` layers, the Store and iOS icons of 32 px and under) keep the full glyph: when the set has a small glyph, tell the user.
- Either way, list `src-tauri/icons/` once the icons are in (`tauri icon` names its files per release) and give the user that list, marking the files from the set.
