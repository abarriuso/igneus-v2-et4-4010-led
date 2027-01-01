"""Export display-frame STLs as print-ready STLs: optional rotation, then centered on XY with min Z = 0.

Usage: export_print.py IN OUT [lay_on_front | lay_on_min_y | upside_down]
  lay_on_front: rotate (x, y, z) -> (x, z, -y) so the max-Y face ends up on the bed.
  lay_on_min_y: rotate (x, y, z) -> (x, -z, y) so the min-Y face ends up on the bed.
  upside_down:  rotate (x, y, z) -> (x, -y, -z) so the top face ends up on the bed.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from stlinfo import bounds, read_stl, write_stl  # noqa: E402

src, dst = sys.argv[1], sys.argv[2]
mode = sys.argv[3] if len(sys.argv) > 3 else None
tris = read_stl(src)
if mode == "lay_on_front":
    tris = [tuple((v[0], v[2], -v[1]) for v in t) for t in tris]
elif mode == "lay_on_min_y":
    tris = [tuple((v[0], -v[2], v[1]) for v in t) for t in tris]
elif mode == "upside_down":
    tris = [tuple((v[0], -v[1], -v[2]) for v in t) for t in tris]
elif mode is not None:
    sys.exit(f"unknown mode {mode}")
mn, mx = bounds(tris)
off = (-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2])
write_stl(dst, [tuple(tuple(v[i] + off[i] for i in range(3)) for v in t) for t in tris])
print(f"{Path(dst).name}: {len(tris)} tris, size {mx[0]-mn[0]:.1f} x {mx[1]-mn[1]:.1f} x {mx[2]-mn[2]:.1f} mm")
