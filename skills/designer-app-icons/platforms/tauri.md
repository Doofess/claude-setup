# Tauri 2

The set, in `design/export/tauri/`, from the `plate` variant:
- `app-icon.png`, 1024 px: the input of Tauri's own icon command.
- `32x32.png`, `128x128.png`, `128x128@2x.png` (256 px) and `icon.png` (512 px).
- `icon.ico`, layers 32, 16, 24, 48, 64 and 256 px. The 32 px layer comes first: Tauri shows the first layer in development.

Into the app, after the user's yes:
- Windows and Linux: copy the PNGs and `icon.ico` into `src-tauri/icons/`, the files `tauri.conf.json`'s `bundle.icon` lists by default.
- macOS and mobile need `icon.icns` and the Android and iOS sets as well. In the app's folder, `npx tauri icon design/export/tauri/app-icon.png` writes the whole set into `src-tauri/icons/`, replacing the files above with its own renders of the same picture. Its `icon.ico` starts at 16 px (2.13.0), so copy the set's `icon.ico` back over it.
- `tauri icon` names its files per release: list `src-tauri/icons/` after it runs and give the user that list.
