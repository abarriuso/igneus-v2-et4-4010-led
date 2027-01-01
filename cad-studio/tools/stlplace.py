"""Write a translated copy of an STL: --center puts bbox center XY at origin and min Z at 0, then applies offset.

Usage: stlplace.py IN OUT [dx dy dz] [--keep]   (--keep: don't normalize, only offset)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from stlinfo import bounds, read_stl, write_stl  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
keep = "--keep" in sys.argv
src, dst = args[0], args[1]
off = [float(x) for x in args[2:5]] if len(args) >= 5 else [0.0, 0.0, 0.0]
tris = read_stl(src)
mn, mx = bounds(tris)
base = [0.0, 0.0, 0.0] if keep else [-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2]]
shift = [base[i] + off[i] for i in range(3)]
write_stl(dst, [tuple(tuple(v[i] + shift[i] for i in range(3)) for v in t) for t in tris])
print(f"{Path(dst).name}: shift=({shift[0]:.2f},{shift[1]:.2f},{shift[2]:.2f})")
