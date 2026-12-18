# CONTEXT – Digonto Images

> Read this first. It says what this repo is and the rules for working in it.
> Status, version and open work are in [PROJECT_NOTES.md](PROJECT_NOTES.md).

## What it is
**Digonto Images** – Photo editing with layers, selections, brushes, adjustments and filters.

One of the Digonto (দিগন্ত) programs by Razaur (GitHub org **digontodev**, site digonto.dev).
Free and open source (AGPL-3.0-or-later), works fully offline: no account, no tracking, no self-update over the internet.
It is a default app of **DigontoOS** (our Debian 13 + GNOME desktop) and also runs on Windows 10/11, macOS 13+ (Intel and M chip) and Ubuntu 24.04+ / Debian 13+.

## Tech
- Python 3.12 + PySide6 (Qt 6). Entry point: `digonto_images.py`.
- Import check used by the builder: `import PySide6.QtWidgets, numpy, PIL; import imgkit.doc, imgkit.adjust, imgkit.filters, imgkit.canvas`
- Debian packages the .deb depends on: libxcb-cursor0
- Package name on Linux: `digonto-images` (desktop id = package name, WM class `digonto-images`).

## Structure
- `digonto_images.py` (1087 lines) **(entry point)** – Digonto Images - layers, selections, brushes, adjustments and filters. A photo editor in the Digonto look.
- `digonto_ui.py` (1947 lines) – shared Digonto look (colours, glass, buttons, gear) – same file in every app
- `digonto_frame.py` (2032 lines) – frameless glass window: round macOS-style buttons, move/resize/snap, top-bar menus, `_GlassPopups`
- `digonto_dock.py` (744 lines) – dockable side panels
- `digonto_sides.py` (383 lines) – side bars / panels
- `imgkit/` – package:
  - `__init__.py` (2 lines) – Digonto Images - a layered photo editor on Qt and NumPy.
  - `adjlayers.py` (30 lines) – Adjustment layers: a setting that changes everything below it and can be edited again at any time.
  - `adjust.py` (239 lines) – Color adjustments on RGBA uint8 arrays (straight alpha). Each returns a new array; alpha is kept.
  - `arr.py` (46 lines) – QImage <-> NumPy. Layers are stored as RGBA8888 with premultiplied alpha (what Qt paints fastest).
  - `canvas.py` (416 lines) – The picture view: zoom, pan, checkerboard, selection outline, and the active tool.
  - `dialogs.py` (442 lines) – Dialogs: new picture, sizes, adjustments with live preview, curves, levels, text.
  - `doc.py` (365 lines) – The document: layers, selection, undo history and the merged picture.
  - `fileio.py` (297 lines) – Open and save: pictures (PNG JPG WebP BMP GIF ICO TGA SVG) and the layered .dimg project (.pimg from older versions still opens) (a zip with one PNG per layer).
  - `filters.py` (162 lines) – Filters on RGBA uint8 arrays (straight alpha). Blurs work on premultiplied colors so edges stay clean.
  - `fx.py` (155 lines) – Dialogs for layer styles and for adjustment layers (live preview, Cancel puts everything back).
  - `ops.py` (636 lines) – Whole-picture and layer operations. Every one is a single undo step.
  - `panels.py` (1037 lines) – Side panels: Navigator, Colour, Layers, History, and the tool options bar.
  - `presets.py` (401 lines) – Photoshop preset files: brushes (.abr), gradients (.grd), swatches (.aco, .act).
  - `pro.py` (753 lines) – Photoshop extras without big libraries (NumPy + Qt only):
  - `psd_text.py` (212 lines) – Reads the text inside Photoshop text layers (the 'TySh' block): the words,
  - `psd_textw.py` (225 lines) – Writes Photoshop text layers (the 'TySh' block) so a saved .psd keeps its text editable in Photoshop.
  - `psdio.py` (510 lines) – Photoshop .psd reader and writer (own code, no libraries).
  - `quickadjust.py` (182 lines) – ADJUST in the side panel (prototype): Brightness, Contrast, Saturation, Warmth as live sliders on the active layer.
  - `render.py` (191 lines) – Drawing one layer into the picture: layer mask, layer styles (shadow, glow, stroke, colour overlay) and adjustment layers.
  - `retouch.py` (378 lines) – Retouching brushes: clone stamp, healing brush, spot healing, smudge, blur, sharpen, dodge, burn.
  - `select.py` (204 lines) – Selections: a 0-255 mask the size of the picture, plus an outline for the marching ants.
  - `state.py` (38 lines) – Settings shared by the tools and the panels.
  - `toolicons.py` (67 lines) – Tool icons: thin line drawings in the prototype's style (24x24 SVG, round ends), no image files needed.
  - `toolpanel.py` (486 lines) – Tool buttons (fixed size, so the column never changes width) and the Properties panel.
  - `tools.py` (847 lines) – The tools. Each tool gets mouse events in picture coordinates from the canvas (c).
  - `transform.py` (365 lines) – Free transform with handles (Ctrl+T), quick selection brush, colour range.
- `assets/` – icons (`<slug>-256.png` etc.), `screenshots/` for the Digonto Store (max 4, < 1 MB)
- `packaging/build.py` – PyInstaller + .deb/.dmg/Inno Setup builder (arch-aware); `launcher.py` – start wrapper
- `digonto-app.json` – the app's manifest: name, **version**, entry, shipped files, import check, apt deps, desktop categories/keywords
- `requirements*.txt` – pinned versions with SHA-256 hashes (`pip install --require-hashes`)
- `.github/workflows/release.yml` – builds and publishes; `dco.yml` – checks Signed-off-by

## Run from source
```
python3 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r requirements.txt
python digonto_images.py
```

## Build and release
- `.github/workflows/release.yml` builds on 5 runners: `ubuntu-24.04` (amd64 .deb), `ubuntu-24.04-arm` (arm64 .deb),
  `windows-latest` (Inno Setup .exe), `macos-15-intel` and `macos-15` (.dmg).
- Publish: push a tag `vX.Y.Z`, or **Actions → Release → Run workflow** with *publish* ticked (version is read from `digonto-app.json`).
- Fixed asset names (stable links for digonto.dev): `digonto-images-windows.exe`, `digonto-images-macos-mchip.dmg`, `digonto-images-macos-intel.dmg`,
  `digonto-images-linux.deb`, `digonto-images-linux-arm64.deb`.
- To ship a change: raise `version` in `digonto-app.json` (and the version in the code if it has one), commit, release.
  The version must always go **up**.

## How it reaches DigontoOS
`digontodev/digonto-os-update` lists this repo in `apps.list`. Every hour it takes the newest (non-pre-)release's
Linux .debs (amd64 + arm64), signs them into the apt repo, and PCs get them with `sudo apt update && sudo apt upgrade`
(or Settings → Updates). The Digonto Store page is built from `digonto-app.json` + `assets/digonto-images-256.png` + `assets/screenshots/`.
The .deb must install on plain Debian 13 using Debian packages only.

## Rules (keep them)
- **The icon comes from `digontodev/digonto-brand`.** Change it there, then run `tools/sync-brand.sh` (copies the
  app pack into `assets/`). Every release runs it too when the organisation secret `BRAND_TOKEN` is set.
- **Offline, always.** No sending user data anywhere, no phone-home, no self-updates.
- **Light.** Few dependencies (stdlib + what is in requirements.txt, pinned with hashes); no idle timers or polling;
  animations only when visible. DigontoOS must run well on old PCs and save battery.
- **Look: Digonto Dusk** – night #1D1548 → plum #7B2A74 → rose #D8456A; on/selected/main buttons plum→rose;
  soft white glass hover; close dot rose #E8577E. Glass frame, solid work areas; transparency 94 % by default
  (range 94–100, `glass_opacity` in settings.json). Selectable themes on the OS: Night Sky, Ocean, Sunset.
- Round macOS-style window buttons; 4 px glass rim (2 px on small windows); menus and dialogs in our glass.
- Settings button = white Digonto gear with a round hole; gradient only on the main action button.
- `digonto_ui.py` / `digonto_frame.py` are shared by all apps: change them the same way everywhere
  (master copy: digonto-ssh). Keep the arm64 entry when copying `release.yml`.
- Simple English in the interface. Works on Windows, macOS and Linux.
- Commits signed off (`git commit -s`, DCO check). See CONTRIBUTING.md.
