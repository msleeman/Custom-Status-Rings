r"""Build templates/bambu_a1_project_settings.json from a Bambu Studio project.

status_ring.py puts a full Bambu project config (Metadata/project_settings.config) in every 3MF it
writes. Without one, Bambu Studio says the file is from "an old version", loads the geometry only
and keeps the filaments of whatever project is open - so a plate made for 4 AMS colors shows 2.

The template is the project config of a real Bambu Studio A1 project (printer "Bambu Lab A1 0.4
nozzle", process "0.20mm Standard @BBL A1", filament "Bambu PLA Basic @BBL A1"), plus the list of
settings that have one value per filament, so status_ring.py can grow them to 4 filaments.

    py tools\make_project_template.py some_bambu_project.3mf

Save any small project in Bambu Studio with those presets and give it here.

Per-filament settings are found from Bambu's own filament presets (%APPDATA%\BambuStudio\system)
when they are installed, plus name rules (filament_*), and never machine settings (machine_*).
"""
import glob
import json
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if len(sys.argv) < 2:
    sys.exit("usage: py tools\\make_project_template.py some_bambu_project.3mf")
SRC = Path(sys.argv[1])
OUT = ROOT / "templates" / "bambu_a1_project_settings.json"

# per-filament settings that are not in the filament presets (Bambu adds them to the project)
EXTRA_PER_FILAMENT = {"default_filament_colour", "enable_overhang_bridge_fan", "enable_pressure_advance",
                      "pressure_advance", "first_x_layer_part_fan_speed", "ironing_fan_speed",
                      "overhang_threshold_participating_cooling"}
# lists that happen to have 2 values but are not per filament; filament_dev_value_count is one
# "name:count,count" entry per drying setting and is rebuilt by status_ring.py
NOT_PER_FILAMENT = {"start_end_points", "extruder_ams_count", "filament_dev_value_count"}


def preset_filament_keys() -> set:
    base = os.path.join(os.environ.get("APPDATA", ""), "BambuStudio", "system", "BBL", "filament")
    keys = set()
    for f in glob.glob(os.path.join(base, "*.json")):
        try:
            keys |= set(json.load(open(f, encoding="utf-8")).keys())
        except (OSError, ValueError):
            pass
    return keys


def main():
    settings = json.loads(zipfile.ZipFile(SRC).read("Metadata/project_settings.config"))
    n = len(settings["filament_colour"])
    fkeys = preset_filament_keys()
    per, chunks = [], {}
    for k, v in settings.items():
        if not isinstance(v, list) or k in NOT_PER_FILAMENT or k.startswith("machine_"):
            continue
        is_fil = k in fkeys or k.startswith("filament_") or k in EXTRA_PER_FILAMENT
        if not is_fil:
            continue
        if len(v) == n:
            per.append(k)
        elif len(v) % n == 0 and len(v) > n:
            chunks[k] = len(v) // n             # e.g. filament_dev_ams_drying_time: 8 values each
    if not fkeys:
        print("note: Bambu filament presets not found; using name rules only")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({
        "about": "Bambu Studio project settings for a Bambu Lab A1 0.4 nozzle, 0.20mm Standard, "
                 "Bambu PLA Basic. Made by tools/make_project_template.py; status_ring.py grows the "
                 "per-filament settings to 4 filaments and sets the colors and prime tower.",
        "source_filaments": n,
        "per_filament": sorted(per),
        "per_filament_chunks": dict(sorted(chunks.items())),
        "settings": settings,
    }, indent=1), encoding="utf-8")
    print(f"wrote {OUT}: {len(settings)} settings, {len(per)} per filament, {len(chunks)} chunked, "
          f"from {n} filaments, Bambu {settings.get('version')}")


if __name__ == "__main__":
    main()
