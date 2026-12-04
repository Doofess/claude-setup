# Apple (iOS, macOS)

For now Apple icons ship flat, with their layers ready for Icon Composer, which runs only on a Mac: the user expects one in the coming months.

The set, in `design/export/apple/`, from the `full` variant:
- `icon-1024.png`: 1024 px and opaque, since Apple shows transparency as black and App Store Connect refuses it. Apple masks the corners itself, so the background runs full bleed.
- `layers/1-background.svg` and `layers/2-glyph.svg`: the numbered layers for Icon Composer, back to front, on the same 1024 canvas. Icon Composer adds the glass, blur and shadow itself, so a layer holds flat shapes only: no text, filters or masks.

Into the app, after the user's yes: in Xcode, the asset catalog's `AppIcon` takes `icon-1024.png` as its single size. On a Mac, Icon Composer imports the layers in their numbered order.
