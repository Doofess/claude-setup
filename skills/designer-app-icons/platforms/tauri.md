# Tauri 2

The set, in `design/export/tauri/`, from the `plate` variant:
- `app-icon.png`, 1024 px: the input of Tauri's own icon command.
- `32x32.png`, `128x128.png`, `128x128@2x.png` (256 px) and `icon.png` (512 px).
- `icon.ico`, layers 32, 16, 24, 48, 64 and 256 px. The 32 px layer comes first: Tauri shows the first layer in development.

Into the app, after the user's yes:
- Windows and Linux: copy the PNGs and `icon.ico` into `src-tauri/icons/`, the files `tauri.conf.json`'s `bundle.icon` lists by default.
- macOS and mobile need `icon.icns` and the Android and iOS sets as well. In the app's folder, `npx tauri icon design/export/tauri/app-icon.png` writes the whole set into `src-tauri/icons/`, replacing the files above with its own renders of the same picture. Then copy the set's PNGs and `icon.ico` back over them: the CLI's renders lose the small glyph and the 32 px first layer.
- `tauri icon` names its files per release: list `src-tauri/icons/` after the copy-back and give the user that list, marking the files that came from the set.
