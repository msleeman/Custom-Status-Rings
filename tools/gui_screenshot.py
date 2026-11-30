"""Open the window as on a first run (the Default.txt rings), screenshot it, and close it.

A smoke test for the window: it must open without errors and look right.
Writes window.png and plate_preview.png into the folder given
(default docs). Your saved settings are not read or changed.

    py tools\\gui_screenshot.py docs
"""
import sys
import tempfile
import tkinter as tk
from pathlib import Path

from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import status_ring as s  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else "docs")
out.mkdir(parents=True, exist_ok=True)
# use the default AMS colors, never your saved settings
s.SETTINGS_FILE = Path(tempfile.gettempdir()) / "status_ring_screenshot_settings.json"
s.SETTINGS_FILE.unlink(missing_ok=True)


def grab(win, name):
    win.update()
    win.lift()
    win.attributes("-topmost", True)
    win.update()
    x, y, w, h = win.winfo_rootx(), win.winfo_rooty(), win.winfo_width(), win.winfo_height()
    ImageGrab.grab((x, y, x + w, y + h), all_screens=True).save(out / name)
    win.attributes("-topmost", False)
    print(f"{name}: {w} x {h}")


def fake_mainloop(self, n=0):
    h = self._status_ring

    def step1():
        grab(self, "window.png")
        h["fill_plate"]()
        self.after(400, step3)

    def step3():
        h["plate_preview"]()
        self.after(1500, step4)

    def step4():
        win = [w for w in self.winfo_children() if isinstance(w, tk.Toplevel)][-1]
        grab(win, "plate_preview.png")
        self.destroy()

    self.after(1500, step1)
    tk.Misc.mainloop(self)


tk.Tk.mainloop = fake_mainloop
# no rings given and no saved settings: it opens the way it does on a first run, with Default.txt
s.run_gui(s.RingParams())
