# Media Wall app icon

Original raster icon generated with the built-in imagegen tool on 2026-10-08.
The master stays in this directory; browser exports are generated with:

```powershell
.\.venv\Scripts\python.exe scripts/export-app-icons.py
```

Prompt: Create one original square opaque app icon on near-black #08090b, with a centered bold teal #94d4be display outline containing one solid white portrait poster panel. Thick clean shapes, generous margins, recognizable at 16 pixels. No lettering, weather imagery, watermark or tiny details. Square outside corners for operating-system masking.

The application serves only the favicon and PNG exports through fixed public `/app-icons/` routes. No credentials or display data are embedded.
