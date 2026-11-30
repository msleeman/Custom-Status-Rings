---
name: status-ring-maker
description: Make, change or fix the custom condition/status rings in this repo (status_ring.py) - tabletop condition rings for 1 inch mini bases, printed in two colors on a Bambu Lab printer with an AMS. Use when asked to make a plate of rings, add words or filaments, change the ring geometry or font, or debug a 3MF that Bambu Studio will not load.
---

# Status Ring Maker

`status_ring.py` turns up to 21 words into a Bambu Studio 3MF plate of condition rings for 1 inch
bases (font locked to Tahoma Bold). Each ring can use any of 4 filaments (AMS slots) for
the ring and for its letters, and can have its letters
on the ring or hanging half off the edge (the "hang off" style, the default).

Licensing: never copy, measure, render or put in the repo other people's published ring files
(e.g. MakerWorld models under a Standard Digital File License: no sharing, no remixes). Their
README credit is a general thanks only. Design changes come from the user, not from someone's model.

## Making rings (the usual request)

Dependencies (once): `py -m pip install -r requirements.txt` (the tools also need `requirements-dev.txt`).

Printer: **Bambu Lab A1 only for now** (`A1_BED = 256`, `PRINTER_NAME`); say so when it matters.
A full A1 plate is 24 hang-off rings (the default style, `DEFAULT_HANG = True`) or 35 when every ring has
its letters on the ring (`plate_fit(specs, p)`: the grid
minus the top-left spot, kept for the prime tower - `PRIME_TOWER_SPOT`), and a full
plate is the default ring count in the window and on the command line (`--count`).

- Window: `py status_ring.py` - panels: **AMS colors** (top), **Rings** (21 slots: text, ring/letters
  filament pickers "1 Gray" etc.; an **Advanced** switch shows Hang off and Thick mm - with it off
  the switch ONLY shows/hides those columns: every ring keeps and prints its own values Advanced on or off
  (the user wants a loaded list's thicknesses kept), `hidden_note()` says "N rings use advanced settings"
  while they are hidden; `specs()` == `raw_specs()`, and the values persist in the settings
  file; **Clear**; **Load list...** replaces every slot and the AMS colors - slots past the list are emptied), **Plate** and **Manage Print** (Preview plate / Export 3MF emphasized on the left,
  Load / Save list on the right) - Plate and Manage Print in column 0 so they match the Rings width,
  the ring preview to the right spanning them; an **AMS colors** section at the top (name + color per AMS
  slot, used by the previews and the exported project; swatch = custom color; presets in
  `FILAMENT_COLORS`, defaults `DEFAULT_AMS` = Red, Green, White, Black, as in Default.txt), **Fill A1 plate** (repeat the
  slots to a full plate), **Preview plate...** (all rings on the A1 plate in AMS colors, live), **Export 3MF...**,
  **Save list... / Load list...** (the list file also stores the AMS colors, see below).
- Command line:
  - `py status_ring.py Haste Slowed Hex` -> 24 hang-off rings, 8 of each (words are repeated to fill the plate).
  - `py status_ring.py Haste@3/2 Hex@1/3/onring/1.2mm` -> `word@RING/LETTERS[/onring|/hang][/T mm]`
    filaments, style and ring thickness; others use `--ring-filament` / `--text-filament`
    (default 4 / 3: Black ring, White letters; empty slots at start and after Load list use these too, but **Clear** sets every slot to AMS slot 1 ring / slot 2 letters, as the user asked), `--on-ring`
    (letters on the ring; hang off is the default and the old `--hang-off` does nothing) and `--thickness`.
  - `py status_ring.py --list examples\spells_4_filaments.txt` -> lines
    `word | ring | letters | style | thickness` (style `on ring` or `hang off`; both last fields optional).
  - `--count N` (default: a full plate; more goes to `_plate2.3mf`), `--full-plate` (same as the default),
    `--no-fill`, `--out file.3mf`, `--once` (word printed once), `--spacing mm`, `--stl`.
- After writing a plate, run `py tools\verify_3mf.py <file>.3mf` and report what it prints.
- Every 3MF carries a full A1 project with 4 filaments in the AMS colors (window: its AMS colors;
  CLI: the window's saved colors, overridden by `#ams` lines in `--list`).

Repeat rule (`plan_plate`): with fewer entries than `count`, each entry gets `count // n` rings and
the first `count % n` entries get one more; repeats sit next to each other on the plate. An entry is
(`RingSpec`: word, ring filament, letters filament, hang, thickness), so the same word with
other filaments, style or thickness is a separate entry. Thickness = the flat ring
(`base_height`, `DEFAULT_THICKNESS` 0.8, `MIN_THICKNESS`..`MAX_THICKNESS` 0.6..2.0 in `THICKNESS_STEP`
0.2 mm steps so it matches whole layers; the window snaps typed values with `snap_thickness` (halves
round up), list files and `--thickness` must already be on a step or `check_thickness` raises);
the letters always stand `text_height` (1.9) above it, hang-off letter columns go from z 0 to the top. `spec_params(spec, p)` gives the `RingParams` for an entry
(its thickness, `p.hanging()` for hang-off); the export, both previews,
`plate_fit` and `build_plan` all go through it.

List file format (`write_list_file` / `read_list_file` / `read_list_colors` / `read_list_options`).
`#setting` lines hold the window's plate options (`PlateOptions`: advanced, word printed twice/once,
letter spacing 0..1.5 mm, repeat on/off, rings N or `full plate`); lists without them get the
defaults. Load list applies them, Save list writes them, and `--list` on the command line uses them
unless `--once` / `--spacing` / `--count` / `--no-fill` / `--full-plate` say otherwise:

```
#ams 1 | Gray | #8e9089          <- AMS colors, restored by Load list (comment lines for the CLI)
Haste | 3 Red | 1 Gray          <- color names after the numbers are only reminders
Bardic Inspiration | 1 | 2 | hang off   <- 'hang off'/'on ring'; omitted = hang off; any order
Haste | 3 | 1 | 1.2 mm          <- ring thickness, needs the 'mm'
```

Older lists have a notch column ('notch' / 'no notch' / yes / no / plain ...): notches were removed
(the plain ring prints better), so `_OLD_WORDS` are read and ignored to keep those files loading.

```
```

The list file keeps the colors for the window; the exported 3MF also carries them, in its
`project_settings.config` (see below).

## Geometry (keep these unless the user asks)

| What | Value | `RingParams` field |
|---|---|---|
| Inside / outside radius | 13.20 / 19.05 mm (26.4 mm hole fits a 25.4 mm base) | `inner_r`, `outer_r` |
| Ring thickness | 0.80 mm, flat, no fillets | `base_height` |
| Letters | raised **1.90 mm** on top (2.70 mm total), vertical walls, no bevel | `text_height` |
| Letter height | 3.35 mm caps, baseline at r = 18.55, tops point at the center | `cap_height`, `baseline_r` |
| Word | twice, reading counter-clockwise. Built at 0 / 180 deg (3 and 9 o'clock), then the finished ring is turned -90 deg so the words sit at 12 and 6 o'clock - in both previews, the plate layout and the 3MF | `copies`, `rotation`, `_turn()`, `shown_outline()` |
| Longest copy | 155 deg with 2 copies (340 / copies - 15, keeps the copies apart) | `_arc_limit()` |
| Font | **locked to Tahoma Bold** (`tahomabd.ttf`; regular Tahoma is too thin to print). Do not add font choice back unless asked: it was removed because it made the tool less usable. `RingParams.font_path` remains only for developer tests | `FONT_NAME`, `_TAHOMA_BOLD`, `letter_spacing` |
| Hang-off style | letters 4.5 mm, baseline at `outer_r + 0.5 * 4.5` = 21.3 mm, so half is past the rim; solid letter columns from z 0 to 2.7, ring part has matching cut-outs (no overlap); letters still kept out of the hole; footprint ~43 x 41 mm | `hang_off`, `hang_cap_height`, `hang_fraction`, `RingParams.hanging()` |

Too-long words: squeeze sideways down to `min_condense` (55%), then shrink the whole word; warn under
2.2 mm letter height. Letters are always clipped to the ring outline so nothing overhangs the edge
(in hang-off style, to the same outline with the rim pushed out past the letters).

Plate: 2 mm gaps, 6 columns on the 256 mm A1 plate (21 rings = 6 x 4 grid, full plate = 6 x 6 - 1 = 35;
with hang-off rings 5 x 5 - 1 = 24; spot 0, top left, is the prime tower's). Spacing comes from `ring_footprint(p)`, which for hang-off reaches to the
baseline as far round as the longest allowed word, and `RingBuild.footprint` carries it into the export.
The previews use `ring_shapes()` (cached top-view shapes, no meshes) and `_layout_positions()`, the same
layout the 3MF export uses, so the plate preview matches the file.

## 3MF rules learned the hard way

- Write the layout Bambu Studio writes itself: `3D/3dmodel.model` holds one assembly object per ring
  whose `<component p:path="/3D/Objects/ring_N.model">` entries point at mesh objects in per-ring files,
  every one listed in `3D/_rels/3dmodel.model.rels`; `p:UUID` on objects, components, build and items
  (the production extension is `requiredextensions="p"`).
- `Metadata/model_settings.config`: per object a `name`, object `extruder`, and one `<part>` per mesh
  with `name` (ring / text), identity `matrix`, `extruder` and `mesh_stat`; plus a `<plate>` with one
  `model_instance` per object. `Application` metadata must start with `BambuStudio-` or Bambu ignores
  the config (and the filament choices).
- ALWAYS write a full `Metadata/project_settings.config` (plus `slice_info.config`). Without it
  Bambu Studio 02.09 says "The 3mf was generated by an old version of Bambu Studio, loading geometry
  data only" and keeps the open project's filaments, so a 4-color plate shows 2 colors. It is built
  by `bambu_project_settings()` from `templates/bambu_a1_project_settings.json` (a complete A1 /
  0.20mm Standard / PLA Basic project made by `tools/make_project_template.py` from a real Bambu
  project; it lists which settings are per filament, found from Bambu's own filament presets).
  Per-filament lists are grown to 4, `filament_dev_*` lists in chunks, `filament_dev_value_count`
  rebuilt, `different_settings_to_system` / `inherits_group` are [process, filaments..., printer].
  Colors = AMS colors; `flush_volumes_matrix` (row = from, column = to) is estimated from color
  brightness (fit to Bambu's black->white 677 / white->black 197). Never write a partial config.
- Prime tower: `wipe_tower_x` / `wipe_tower_y` (front-left corner) put it in the free top-left spot
  (`prime_tower_box()`); Bambu's A1 default (15, 221) sits on the top-left ring and warns "Prime
  Tower is too close to others". `model_settings.config`'s plate also gets `filament_map_mode` /
  `filament_maps` like Bambu writes.
- The letters sit ON the ring (z 0.8 to 2.7), or in hang-off style stand beside it in its cut-outs
  (z 0 to 2.7), instead of overlapping it, so there is no question of
  which part wins in the overlap. Separate parts (not painted faces) are easy to recolor in Bambu, so keep parts.

## Gotchas

- Font choice was removed (a font list window, "Use Tahoma Bold" / "Font file..." buttons, a font
  label, `--font` and `--list-fonts`) because it made the tool less usable; the font is Tahoma Bold.
  If it ever comes back: the Windows Fonts folder is a shell view that file dialogs show as EMPTY
  ("No items match your search"), so installed fonts have to be listed from the registry key
  `HKLM/HKCU SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts`.

- Font contours are filled even/odd by containment (`_contours_to_geom`), which works for TrueType and CFF.
- The window calls `SetProcessDpiAwareness(1)` on Windows and scales the canvas, or it is blurry and
  screenshots are clipped on 125%/150% displays.
- The window saves slots ({word, ring, letters, hang, thickness}; `_saved_slots()` also reads the
  older [word, ring, letters, notch, hang, thickness] lists), the plate options (advanced, copies,
  spacing, repeat, rings: a number or "full"; `_saved_options()`) and AMS colors (`ams`: [name, hex] per slot) to
  `~/.status_ring_settings.json` on close (AMS color changes in the top section apply at once).
  At start the window shows those saved slots (so the last list loaded comes back). When nothing is
  saved, or every slot was left empty, it loads `Default.txt` (`DEFAULT_LIST`, an ordinary ring list
  in the repo root) - and its `#ams` colors only if no AMS colors were saved. Words on the command
  line win over both.
- More than 4 spools: change `MAX_FILAMENTS` (and `DEFAULT_AMS`) at the top of the script.
- App icon: `tools/make_icon.py` draws a black ring with "CUSTOM" over the top and "STATUS" along
  the bottom in yellow Tahoma Bold, into `assets/icon.png` / `icon.ico`. The window sets it with
  `iconphoto` only - on Windows (Tk 9.0) calling `iconbitmap` as well makes the title bar show the
  generic program icon. `SetCurrentProcessExplicitAppUserModelID` gives the taskbar our icon
  instead of Python's. App name `APP_NAME` = "Custom Status Rings" (window title "Custom Status
  Rings (Bambu Lab A1)"; it was called "Custom Tokens" before).
- Panel titles are bold (`Panel.TLabelframe` style); the ring preview is its own "Ring Preview" panel.
- Removed on request: the notches (the plain ring prints better), the AMS Reset button, the D&D conditions button, the AMS colors dialog/button (now the top
  section) and the plate summary text under the plate options.

## Checking changes

1. `py tools\verify_3mf.py <file>.3mf` on a plate you built (e.g. from `examples\*.txt`): every mesh watertight, right filaments.
2. Geometry or font changes: build a plate, look at it with `tools\render_plate.py`, and slice it
   with Bambu Studio's command line if it is installed.
3. Window changes: `py tools\gui_screenshot.py docs` writes window.png and plate_preview.png with
   the default AMS colors (it never reads your saved settings) - look at both.
- A saved ring count is kept only when it is less than a full plate; otherwise "full plate" is saved,
  which follows what fits (an old fixed count of 21 once left the last spots of a 24-ring plate empty).
4. Plate layout: `py tools\render_plate.py <file>.3mf plate.png`.
5. Bambu Studio's command line (C:\Program Files\Bambu Studio\bambu-studio.exe) can slice a plate to
   check it: its result.json has warning_message (empty when fine) and each object's bounding box.

## Windows installer (releases)

- **Rebuild the installer after every update** that changes what it bundles (status_ring.py,
  Default.txt, examples/, assets/icon.png, templates/, LICENSE): `powershell -ExecutionPolicy Bypass
  -File installeruild.ps1`. The user tests with the installed program, so a stale build looks like a
  bug. Docs-only changes need no rebuild. Rebuilding is not publishing: a release needs the user's OK.

- `APP_VERSION` in status_ring.py is the version (`--version` prints it). Bump it for a release.
  Add a short section for the new version at the top of CHANGELOG.md (newest first; the release
  page notes can be longer). Also change the version in the README's Download link (`releases/download/vX.Y.Z/CustomStatusRings-Setup-X.Y.Z.exe`)
  after publishing the release with `gh release create vX.Y.Z ... build/installer/CustomStatusRings-Setup-X.Y.Z.exe`.
- `installer\build.ps1`: PyInstaller (`--windowed`, onedir) puts the program in
  `build\dist\CustomStatusRings\`, with Default.txt, assets\icon.png, templates\ and examples\ added
  next to status_ring.py inside `_internal\` (the code finds them via `Path(__file__).parent`); then
  Inno Setup (`installer\CustomStatusRings.iss`, per-user install, no admin) makes
  `build\installer\CustomStatusRings-Setup-<version>.exe` (~27 MB). `build/` is gitignored.
- Needs `py -m pip install pyinstaller` and `winget install JRSoftware.InnoSetup` (user scope:
  `%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe`).
- Check a build: the exe also takes the command-line arguments (`CustomStatusRings.exe --list x.txt
  --out y.3mf`, then verify_3mf and a Bambu slice), and a silent install to a temp folder
  (`/VERYSILENT /NOICONS /CURRENTUSER /DIR=...`), start it, then `unins000.exe /VERYSILENT`.
- The installer is not code-signed, so Windows SmartScreen warns on first run ("More info" ->
  "Run anyway"). The installed program shares `~/.status_ring_settings.json` with the script.
