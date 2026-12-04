# Web and PWA

The set, in `design/export/web/`:
- `icon.svg`: the `plate` variant, for browsers that take an SVG favicon.
- `favicon.ico`: layers 16, 32 and 48 px, from the `plate` variant.
- `apple-touch-icon.png`: 180 px, opaque, from the `full` variant; iOS rounds its corners itself.
- `icon-192.png` and `icon-512.png`: the manifest's icons, from the `plate` variant.
- `icon-maskable-512.png`: 512 px, opaque, from the `maskable` variant: the platform may crop it to any shape that keeps the centred circle of radius 40%.

Into the site, after the user's yes: copy the files to the folder served at the site's root (`public/` in most builds), then give the user these lines to add:

```html
<link rel="icon" href="/favicon.ico" sizes="32x32">
<link rel="icon" href="/icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
```

and, in the web app manifest's `icons`:

```json
{ "src": "/icon-192.png", "sizes": "192x192", "type": "image/png" },
{ "src": "/icon-512.png", "sizes": "512x512", "type": "image/png" },
{ "src": "/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable" }
```
