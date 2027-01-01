"""Finds the OpenSCAD command line program (used by server.py and tools/build_all.py)."""
import os
import shutil
import sys
from pathlib import Path


def find_openscad():
    """Path of OpenSCAD: on the PATH, or where its Windows installer puts it. Exits if there is none."""
    for name in ("openscad.com", "openscad"):
        found = shutil.which(name)
        if found:
            return found
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        for exe in ("openscad.com", "openscad.exe"):
            p = Path(base) / "OpenSCAD" / exe
            if p.exists():
                return str(p)
    sys.exit("OpenSCAD not found: install it or put it on the PATH.")
