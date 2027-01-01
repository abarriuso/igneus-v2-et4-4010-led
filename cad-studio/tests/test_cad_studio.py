"""Tests of CAD Studio's server and STL tools. No packages needed:

  python -m unittest discover -s cad-studio/tests
"""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import meshes  # noqa: E402
import server  # noqa: E402
import stlinfo  # noqa: E402

# a 10 mm tetrahedron, corners outwards
A, B, C, D = (0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 10.0, 0.0), (0.0, 0.0, 10.0)
TETRA = [(A, C, B), (A, B, D), (A, D, C), (B, C, D)]


class Workspace(unittest.TestCase):
    """The server's folders, in a temporary place."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("PARTS", "BUILD", "REFS", "VIEWER"):
            folder = self.root / name.lower()
            folder.mkdir()
            patch = mock.patch.object(server, name, folder)
            patch.start()
            self.addCleanup(patch.stop)
        server.parts.clear()
        (server.PARTS / "cube.scad").write_text("// color: #ff0000\n// variant: flat, one\ncube(1);\n", encoding="utf-8")


class Build(Workspace):
    def build(self, run):
        with mock.patch.object(server.subprocess, "run", side_effect=run), mock.patch("builtins.print"):
            server.build("cube")
        return server.parts["cube"]

    @staticmethod
    def openscad(cmd, **_):
        stlinfo.write_stl(cmd[2], TETRA)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    def test_a_good_build_is_published_with_the_hints_of_its_source(self):
        info = self.build(self.openscad)
        self.assertEqual((info["status"], info["version"]), ("ok", 1))
        self.assertEqual((info["color"], info["variant"]), ("#ff0000", "flat, one"))
        self.assertTrue((server.BUILD / "cube.stl").exists())
        self.assertFalse((server.BUILD / "cube.tmp.stl").exists())

    def test_a_missing_openscad_is_an_error_and_not_an_endless_build(self):
        def missing(*_, **__):
            raise FileNotFoundError("openscad")
        info = self.build(missing)
        self.assertEqual(info["status"], "error")
        self.assertIn("openscad", info["log"])

    def test_an_stl_that_cannot_be_replaced_is_an_error(self):
        with mock.patch.object(server.os, "replace", side_effect=PermissionError("in use")):
            info = self.build(self.openscad)
        self.assertEqual((info["status"], info["version"]), ("error", 0))
        self.assertIn("in use", info["log"])

    def test_a_missing_original_part_is_an_error_even_if_openscad_ends_well(self):
        def run(cmd, **_):
            stlinfo.write_stl(cmd[2], TETRA)
            return subprocess.CompletedProcess(cmd, 0, b"", b"WARNING: Can't open import file 'x.stl'")
        self.assertEqual(self.build(run)["status"], "error")
        self.assertFalse((server.BUILD / "cube.stl").exists())


class Http(Workspace):
    def setUp(self):
        super().setUp()
        (server.VIEWER / "index.html").write_text("<h1>viewer</h1>", encoding="utf-8")
        (self.root / "secret.txt").write_text("no", encoding="utf-8")
        httpd = server.Server(("127.0.0.1", 0), server.Handler)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.port = httpd.server_port

    def ask(self, path, method="GET"):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.request(method, path)
        r = conn.getresponse()
        return r.status, r.read()

    def test_the_viewer_and_the_sources_are_served(self):
        self.assertEqual(self.ask("/"), (200, b"<h1>viewer</h1>"))
        status, body = self.ask("/src/cube.scad")
        self.assertEqual(status, 200)
        self.assertIn(b"cube(1);", body)

    def test_nothing_outside_the_folders_is_served(self):
        self.assertEqual(self.ask("/src/../secret.txt")[0], 403)
        self.assertEqual(self.ask("/src/%2e%2e/secret.txt")[0], 403)
        self.assertEqual(self.ask("/secret.txt")[0], 404)

    def test_head_does_not_tell_about_the_files_of_the_current_folder(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.root)
        self.assertEqual(self.ask("/secret.txt", "HEAD")[0], 405)

    def test_the_state_lists_the_parts(self):
        server.parts["cube"] = {"status": "ok", "version": 3}
        state = json.loads(self.ask("/api/state")[1])
        self.assertEqual(state["parts"]["cube"]["version"], 3)


class Stl(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.src = self.dir / "in.stl"
        stlinfo.write_stl(self.src, TETRA)

    def tool(self, name, *args):
        out = self.dir / "out.stl"
        subprocess.run([sys.executable, str(ROOT / "tools" / name), str(self.src), str(out), *args], check=True, capture_output=True)
        return stlinfo.read_stl(out)

    def test_what_is_written_is_read_back(self):
        self.assertEqual(stlinfo.read_stl(self.src), TETRA)
        self.assertEqual(self.src.stat().st_size, 84 + 50 * len(TETRA))

    def test_ascii_files_are_read_too(self):
        ascii_stl = self.dir / "a.stl"
        ascii_stl.write_text("solid x\n" + "".join(
            "facet normal 0 0 0\nouter loop\n" + "".join(f"vertex {v[0]} {v[1]} {v[2]}\n" for v in t) + "endloop\nendfacet\n"
            for t in TETRA) + "endsolid x\n")
        self.assertEqual(stlinfo.read_stl(ascii_stl), TETRA)

    def test_print_exports_rest_centred_on_the_bed(self):
        for mode, height in (([], 10), (["lay_on_front"], 10), (["lay_on_min_y"], 10), (["upside_down"], 10)):
            with self.subTest(mode=mode):
                mn, mx = stlinfo.bounds(self.tool("export_print.py", *mode))
                self.assertEqual((mn[2], mx[2]), (0, height))
                self.assertEqual((mn[0], mn[1]), (-mx[0], -mx[1]))

    def test_the_named_face_ends_up_on_the_bed(self):
        def on_bed(mode):
            return len({v for t in self.tool("export_print.py", mode) for v in t if v[2] == 0})
        self.assertEqual(on_bed("lay_on_front"), 1)     # only one corner has the largest y
        self.assertEqual(on_bed("lay_on_min_y"), 3)     # and three the smallest
        self.assertEqual(on_bed("upside_down"), 1)      # the tip, at the largest z

    def test_turning_a_part_never_mirrors_it(self):
        def volume(tris):
            return sum(a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2])
                       + a[2] * (b[0] * c[1] - b[1] * c[0]) for a, b, c in tris) / 6
        want = volume(self.tool("export_print.py"))
        for mode in ("lay_on_front", "lay_on_min_y", "upside_down"):
            self.assertAlmostEqual(volume(self.tool("export_print.py", mode)), want, places=2)

    def test_moving_and_turning(self):
        self.assertEqual(stlinfo.bounds(self.tool("stlplace.py", "1", "2", "3", "--keep")), ([1, 2, 3], [11, 12, 13]))
        self.assertEqual(stlinfo.bounds(self.tool("stlxform.py", *"0 -1 0 1 0 0 0 0 1 0 0 5".split())), ([-10, 0, 5], [0, 10, 15]))

    def test_components_are_told_apart(self):
        far = [tuple((x + 50, y, z) for x, y, z in t) for t in TETRA]
        found = meshes.components(*meshes.weld(TETRA + far))
        self.assertEqual([(len(v), len(f)) for v, f in found], [(4, 4), (4, 4)])


if __name__ == "__main__":
    unittest.main()
