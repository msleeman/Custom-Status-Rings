r"""Draw a top-down picture of a 3MF plate written by status_ring.py (ring = dark, text = white).

    py tools\render_plate.py examples\example_7_words_full_plate.3mf plate.png
"""
import sys, zipfile, numpy as np, xml.etree.ElementTree as ET
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
NS="{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"; PR="{http://schemas.microsoft.com/3dmanufacturing/production/2015/06}"
z = zipfile.ZipFile(sys.argv[1]); top = ET.fromstring(z.read("3D/3dmodel.model"))
fig, ax = plt.subplots(figsize=(7,7)); ax.add_patch(plt.Rectangle((0,0),256,256,fc="#ddd"))
for it in top.iter(NS+"item"):
    t = [float(x) for x in it.get("transform").split()]
    obj = [o for o in top.iter(NS+"object") if o.get("id")==it.get("objectid")][0]
    for k, c in enumerate(obj.iter(NS+"component")):
        so = [o for o in ET.fromstring(z.read(c.get(PR+"path").lstrip("/"))).iter(NS+"object") if o.get("id")==c.get("objectid")][0]
        v = np.array([[float(e.get(q)) for q in "xyz"] for e in so.iter(NS+"vertex")])
        f = np.array([[int(e.get(q)) for q in ("v1","v2","v3")] for e in so.iter(NS+"triangle")])
        tri = v[f]; topz = tri[:,:,2].min(1) > v[:,2].max()-1e-4
        col = "#222" if k == 0 else "#fff"
        ax.add_collection(PolyCollection(tri[topz][:,:,:2] + [t[9], t[10]], fc=col, ec=col, lw=0.1))
ax.set_xlim(0,256); ax.set_ylim(0,256); ax.set_aspect("equal"); ax.axis("off"); plt.tight_layout(); plt.savefig(sys.argv[2], dpi=90)
