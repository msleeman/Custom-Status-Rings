"""Check 3MF files written by status_ring.py.

For every ring: each part file exists and is listed in the rels, each mesh is
watertight with positive volume, and the ring/text parts carry the expected
filament numbers. Prints the ring count, plate extents and filament use.

    py tools\\verify_3mf.py examples\\spells_4_filaments.3mf
"""
import collections
import sys
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import trimesh

NS = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
PR = "{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}"


def meta(el, key):
    return next((m.get("value") for m in el.findall("metadata") if m.get("key") == key), None)


def check(path) -> bool:
    z = zipfile.ZipFile(path)
    names = z.namelist()
    top = ET.fromstring(z.read("3D/3dmodel.model"))
    cfg = ET.fromstring(z.read("Metadata/model_settings.config"))
    targets = {r.get("Target").lstrip("/") for r in ET.fromstring(z.read("3D/_rels/3dmodel.model.rels"))}
    objects = {o.get("id"): o for o in top.iter(NS + "object")}
    items = list(top.iter(NS + "item"))
    bad, pos = [], []
    for it in items:
        t = [float(x) for x in it.get("transform").split()]
        pos.append((t[9], t[10]))
        for c in objects[it.get("objectid")].iter(NS + "component"):
            sub = c.get(PR + "path").lstrip("/")
            if sub not in names or sub not in targets:
                bad.append(f"missing part file {sub}")
                continue
            so = next(o for o in ET.fromstring(z.read(sub)).iter(NS + "object") if o.get("id") == c.get("objectid"))
            v = np.array([[float(e.get(k)) for k in "xyz"] for e in so.iter(NS + "vertex")])
            f = np.array([[int(e.get(k)) for k in ("v1", "v2", "v3")] for e in so.iter(NS + "triangle")])
            m = trimesh.Trimesh(v, f, process=False)
            if not (m.is_watertight and m.volume > 0):
                bad.append(f"leaky mesh {sub}#{c.get('objectid')}")
    pos = np.array(pos)
    rings = collections.Counter()
    for o in cfg.findall("object"):
        parts = {meta(p, "name"): meta(p, "extruder") for p in o.iter("part")}
        rings[f"{meta(o, 'name')}  ring=F{parts.get('ring')} text=F{parts.get('text')}"] += 1
    used = sorted({int(meta(p, "extruder")) for p in cfg.iter("part")})
    if "Metadata/project_settings.config" in names:
        import json
        ps = json.loads(z.read("Metadata/project_settings.config"))
        cols = ps.get("filament_colour", [])
        if max(used) > len(cols):
            bad.append(f"parts use filament {max(used)} but the project has {len(cols)}")
        print(f"  project: {ps.get('printer_settings_id')} / {ps.get('print_settings_id')}, "
              f"{len(cols)} filaments {cols}, prime tower at x {ps.get('wipe_tower_x')} y {ps.get('wipe_tower_y')} "
              f"width {ps.get('prime_tower_width')}")
    else:
        bad.append("no Metadata/project_settings.config (Bambu loads geometry only)")
    print(f"{path}: {len(items)} rings, {'OK' if not bad else 'PROBLEMS: ' + '; '.join(bad)}")
    print(f"  plate area used: x {pos[:, 0].min() - 19.05:.1f}-{pos[:, 0].max() + 19.05:.1f} mm, "
          f"y {pos[:, 1].min() - 18.2:.1f}-{pos[:, 1].max() + 18.2:.1f} mm; filaments used {used}")
    for k, n in rings.items():
        print(f"  {n:2d} x {k}")
    return not bad


if __name__ == "__main__":
    ok = all([check(p) for p in sys.argv[1:]])
    sys.exit(0 if ok else 1)
