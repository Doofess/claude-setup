# Electron

The set, in `design/export/electron/`, from the `plate` variant:
- `icon.png`, 1024 px: electron-builder needs 512 px or more, and builds the macOS icon from it.
- `icon.ico`, layers 16, 24, 32, 48, 64, 128 and 256 px: Windows needs a 256 px layer.

Into the app, after the user's yes. Read the app's config first, and copy to the paths it already names:
- electron-builder: its `buildResources` folder, `build/` by default, as `build/icon.png` and `build/icon.ico`. A `win.icon` or `mac.icon` key in `package.json`'s `build` or in `electron-builder.yml` names other paths.
- Electron Forge: `packagerConfig.icon` names a path without an extension (`assets/icon`), and Forge adds `.ico` or `.icns` per platform. `setupIcon` names the Squirrel installer's `.ico`. When neither is set, copy to `assets/icon.ico` and `assets/icon.png` and give the user the line to add, `packagerConfig: { icon: 'assets/icon' }`: the config is theirs to edit.
- No electron-builder or Forge config: the files stay in `design/export/electron/`. Say so.
