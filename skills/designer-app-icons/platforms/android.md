# Android (adaptive)

An adaptive icon is two 108 dp layers, which the launcher masks to its own shape and moves in parallax. Only the centre 66 dp circle is sure to show, so the glyph stays inside it.

The set, in `design/export/android/`:
- `mipmap-<density>/ic_launcher_foreground.png`: the glyph alone on a transparent layer, from the `adaptive` variant: 108, 162, 216, 324 and 432 px for mdpi, hdpi, xhdpi, xxhdpi and xxxhdpi.
- `mipmap-<density>/ic_launcher_background.png`: the background alone, opaque, at the same sizes.
- `mipmap-<density>/ic_launcher.png`: the legacy icon for Android 7.1 and older, from the `plate` variant: 48, 72, 96, 144 and 192 px.
- `mipmap-anydpi-v26/ic_launcher.xml`: the adaptive icon, joining the two layers.
- `playstore-icon.png`: 512 px, opaque, from the `full` variant, for the Play Console; Google Play masks it itself.

Into the app, after the user's yes: copy the `mipmap-*` folders into `app/src/main/res/`; the manifest's `android:icon="@mipmap/ic_launcher"` then finds them. The Play Store icon is uploaded in the Play Console, by the user.

Themed icons (Android 13): a one-colour glyph can serve as the monochrome layer. Offer the user the line `<monochrome android:drawable="@mipmap/ic_launcher_foreground"/>` for `ic_launcher.xml`; the launcher uses only its alpha.
