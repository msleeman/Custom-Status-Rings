# Custom Status Rings

<img src="assets/icon.png" alt="Custom Status Rings icon" width="96" align="right">

Customize the text on your own condition / status rings for tabletop minis (1 inch bases) and print
them in two colors on a 3d printer. This app makes it easy to create up to 21 rings. Each ring can
use any of your 4 AMS filaments for the ring and for the letters.

Advanced settings allow for thicker or thinner rings, as well as a few stylistic changes.

Recommended user flow:
1. Select the filament colors for your printer (up to 4)
2. Create your custom rings (or use some of the default rings)
3. Preview the plate of rings to make sure it works
4. Export the 3MF file
5. Import the 3MF file with Bambu studio and print the rings!

Feel free to submit Pull Requests.  I'd love to add more printer support!

## Download (Windows)

**[Download CustomStatusRings-Setup-1.0.0.exe](https://github.com/msleeman/Custom-Status-Rings/releases/download/v1.0.0/CustomStatusRings-Setup-1.0.0.exe)**
(about 29 MB) and run it. No Python or anything else is needed. It installs for your Windows user
(no admin rights), adds **Custom Status Rings** to the Start menu, and can be uninstalled from
**Settings > Apps** like any other program.

- The installer is not code-signed, so Windows may show "Windows protected your PC". Click
  **More info**, then **Run anyway**.
- The installer is not in the file list above: GitHub keeps it on the
  [Releases](https://github.com/msleeman/Custom-Status-Rings/releases) page (also linked on the
  right of the repo page), along with the notes for each version.

![The window](docs/window.png)

## Setup (once)

**Windows Installer:**  **[Installer CustomStatusRings-Setup-1.0.0.exe](https://github.com/msleeman/Custom-Status-Rings/releases/download/v1.0.0/CustomStatusRings-Setup-1.0.0.exe)**

**Or run it with Python:**

```powershell
py -m pip install -r requirements.txt
```

That is all the app needs. The extra tools in `tools/` are optional; to use them, install
`requirements-dev.txt` instead. It installs everything above plus matplotlib (for
`render_plate.py`) and Pillow (for `gui_screenshot.py` and `make_icon.py`):

```powershell
py -m pip install -r requirements-dev.txt
```

## Use

```powershell
py status_ring.py
```
opens the window:

1. **AMS colors** (the top section) - specify what color is in each AMS slot (e.g. Red, Green, White, Black).
2. **Rings** panel: type words in the 21 slots and pick the ring and letters filament colors for each.
   **Clear** empties the slots. Turn on the **Advanced** switch (bottom of the panel) for two
   more columns: untick **Hang off** to put the letters on
   the ring (hang off is the default), and set **Thick mm** - the flat ring's thickness, 0.6 to
   2.0 mm in 0.2 mm steps (0.6, 0.8, 1.0, 1.2 ...; default 0.8). The letters always stand 1.9 mm
   above the ring, so a 1.2 mm ring is 3.1 mm tall.

   The very first time - or if you leave every slot empty - it starts with the rings in **`Default.txt`**
   (and its AMS colors, if you have not set your own). It is a normal ring list, so edit it,
   or **Save list...** over it, to change the default.

3. **Manage Print** panel: **Preview plate...** shows every ring on the A1 plate in your AMS
   colors (it updates as you edit); **Export 3MF...** writes the file to open in Bambu Studio.
   **Load list...** / **Save list...** (on the right) read and write ring lists.

4. **Save list...** writes the rings to a text file together with your AMS colors and window
   settings (Advanced, word printed, letter spacing, repeat and ring count), so they all come back
   when you **Load list...** it later.  Here is an example file:

   ```
   #ams 1 | Gray | #8e9089
   #ams 3 | Red | #c12e1f
   #setting advanced | off
   #setting word printed | twice
   #setting letter spacing | 0.75 mm
   #setting repeat | on
   #setting rings | full plate
   Haste | 3 Red | 1 Gray | on ring | 0.8 mm
   Raging | 3 Red | 1 Gray | on ring | 1.2 mm
   Bardic Inspiration | 1 Gray | 2 Brown | hang off | 0.8 mm
   ```

![Plate preview](docs/plate_preview.png)

Command line:

```powershell
py status_ring.py Haste Slowed Hex                    # 24 hang-off rings (full A1 plate)
py status_ring.py Haste@3/2 Slowed@4/2 Hex@1/3        # word@RING/LETTERS filaments
py status_ring.py Haste@1/2/onring Hex               # Haste with its letters on the ring
py status_ring.py Haste Hex --on-ring                 # every word on the ring (35 per plate)
py status_ring.py Haste@3/2/1.2mm Hex --thickness 1   # ring thickness per word, or for all (0.2 mm steps)
py status_ring.py --list examples\spells_4_filaments.txt  # lines: word | ring | letters | style | thickness
py status_ring.py Haste Hex --count 10 --out buffs.3mf
py status_ring.py --help
```

Every 3MF is a complete Bambu Studio project for the A1: printer "Bambu Lab A1 0.4 nozzle", process
"0.20mm Standard @BBL A1", and 4 x "Bambu PLA Basic @BBL A1" in your AMS colors, so all 4 filaments
show up when you open it. The top-left spot of the plate is left empty for the prime tower, which
is placed there, so a full plate is 24 hang-off rings (35 with letters on the ring). The project settings come from
`templates/bambu_a1_project_settings.json` (made by `tools/make_project_template.py` from a real
A1 project); the purge (flush) volumes are estimated from the colors - press "Flushing volumes"
in Bambu Studio to recalculate them. Sync the AMS in Bambu so the real spools match. The 3MF itself carries filament numbers, not colors: the printed colors come
from what Bambu has in each slot.

## Files

| Path | What |
|---|---|
| `status_ring.py` | the program (window + command line) |
| `CHANGELOG.md` | what changed in each version |
| `Default.txt` | the rings the window starts with when it has nothing remembered |
| `examples/` | example ring lists (Load list... them in the window) |
| `installer/` | builds the Windows program and installer: `powershell -ExecutionPolicy Bypass -File installer\build.ps1` (needs PyInstaller and Inno Setup) |
| `tools/` | useful extra tools, not required to use the app: check a 3MF (`verify_3mf.py`), draw a plate picture (`render_plate.py`), retake the screenshots (`gui_screenshot.py`), remake the icon or the Bambu project template (need `requirements-dev.txt`) |
| `docs/` | screenshots: the window and the plate preview |
| `assets/` | the app icon (a black ring with "CUSTOM STATUS" in yellow), made by `tools/make_icon.py` |
| `.claude/skills/status-ring-maker/` | Claude Code skill: how this was made and how to change it |

## Known limits

- Bambu Lab A1 only for now (256 x 256 mm plate); other printers' plate sizes are not supported yet.
- The project settings are always A1 0.4 nozzle / 0.20mm Standard / Bambu PLA Basic; change
  them in Bambu Studio after opening if you print with something else.
- The prime tower's position is worked out for a ~25 mm deep tower; Bambu sizes the tower itself,
  so check it in the slicer before printing.
- No kerning (plain letter widths), and long words are squeezed so the two copies never meet.

## License

MIT - see [LICENSE](LICENSE). Free to use, change and share; pull requests are welcome.

## Thanks to
- Thanks to other folks who posted their DnD status rings to Bambu Studio as I used those as inspiration for this project.
