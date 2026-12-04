"""The designer skills' scripts (spec #182), each run as a command on fixtures and judged by what it writes:
`designer-loop`'s (#191) PNGs' sizes and pixels, the review sheet's dimensions, the capture's scale and alpha, the
contrast ratio; `designer-photoshop`'s (#195) preview and export of a throwaway PSD. A script that cannot find its tool
exits 3 and names it on stderr; its case then skips with that line. The Photoshop cases run only with
DESIGNER_PHOTOSHOP_TESTS=1, so a plain run never starts Photoshop (the user's decision of 2026-12-04)."""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "designer-loop", "scripts")
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "designer")
MISSING_TOOL = 3  # the scripts' exit code for "my tool is not installed"


def run(*command, env=None, timeout=120):
    return subprocess.run(list(command), capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env)


def python(script, *args, env=None):
    return run(sys.executable, os.path.join(SCRIPTS, script), *args, env=env)


def read_png(path):
    """(width, height, rows of (r, g, b, a) pixels) of an 8-bit RGBA or RGB PNG, by the standard library alone."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    pos, idat, header = 8, b"", None
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    width, height, depth, colour, _, _, interlace = header
    assert depth == 8 and colour in (2, 6) and interlace == 0, header
    bpp = 4 if colour == 6 else 3
    raw, stride, rows, prev = zlib.decompress(idat), width * bpp, [], bytearray(width * bpp)
    for y in range(height):
        kind, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b, c = prev[i], prev[i - bpp] if i >= bpp else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append([tuple(line[x * bpp:x * bpp + bpp]) + ((255,) if bpp == 3 else ()) for x in range(width)])
        prev = line
    return width, height, rows


class ToolCase(unittest.TestCase):
    def setUp(self):
        self.out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.out, ignore_errors=True)

    def ran(self, r):
        """The run's stdout lines, or a skip that names the missing tool."""
        if r.returncode == MISSING_TOOL:
            self.skipTest(r.stderr.strip())
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.splitlines()


RED, CLEAR = (255, 0, 0, 255), (0, 0, 0, 0)


class RenderTest(ToolCase):
    def test_it_renders_16_32_and_64_px_by_default_each_on_the_pixel_grid(self):
        paths = self.ran(python("render.py", os.path.join(FIXTURES, "mark.svg"), self.out))
        self.assertEqual([os.path.basename(p) for p in paths], ["mark-16.png", "mark-32.png", "mark-64.png"])
        for path, size in zip(paths, (16, 32, 64)):
            width, height, rows = read_png(path)
            self.assertEqual((width, height), (size, size))
            # The fixture is red on its left half only: a render keeps its colour and its transparency.
            self.assertEqual(rows[size // 2][0], RED)
            self.assertEqual(rows[size // 2][size - 1], CLEAR)

    def test_it_renders_the_sizes_it_is_given(self):
        paths = self.ran(python("render.py", os.path.join(FIXTURES, "mark.svg"), self.out, "24", "1024"))
        self.assertEqual([read_png(p)[:2] for p in paths], [(24, 24), (1024, 1024)])

    def test_without_resvg_it_exits_3_and_names_it(self):  # the skip path every resvg case takes on a PC without it
        # No PATH and an empty local app data folder: nowhere resvg could be.
        env = {**os.environ, "PATH": "", "LOCALAPPDATA": self.out}
        r = python("render.py", os.path.join(FIXTURES, "mark.svg"), self.out, env=env)
        self.assertEqual(r.returncode, MISSING_TOOL, r.stderr)
        self.assertIn("resvg", r.stderr)


LIGHT, DARK, BLACK, WHITE = (255, 255, 255, 255), (30, 30, 30, 255), (0, 0, 0, 255), (255, 255, 255, 255)


class SheetTest(ToolCase):
    """The sheet's layout, as its script's docstring draws it: four 608 x 160 panels, light and dark across, full colour
    and one colour down; in each, 16 px padding and gaps around a 128 px view, the 16, 32 and 64 px renders at native
    size from x 160, 192 and 240, and the 16 and 32 px renders zoomed to 128 px from x 320 and 464, all from y 16."""

    def sheet(self, *args):
        svg = os.path.join(self.out, "mark.svg")
        shutil.copy(os.path.join(FIXTURES, "mark.svg"), svg)
        path = self.ran(python("sheet.py", svg, *args))[-1]
        return path, read_png(path)

    def test_the_sheet_lands_beside_the_svg_at_its_fixed_size(self):
        path, (width, height, _) = self.sheet()
        self.assertEqual(path, os.path.join(self.out, "mark-sheet.png"))
        self.assertEqual((width, height), (1216, 320))

    def test_it_shows_the_mark_on_light_and_dark_in_full_colour_and_in_one_colour(self):
        _, (_, _, rows) = self.sheet()
        for (x, y), background, ink in (((0, 0), LIGHT, RED), ((608, 0), DARK, RED),
                                        ((0, 160), LIGHT, BLACK), ((608, 160), DARK, WHITE)):
            self.assertEqual(rows[y + 1][x + 1], background, (x, y))
            for left, size in ((160, 16), (192, 32), (240, 64)):  # native size: red left half, background right half
                self.assertEqual(rows[y + 16 + size // 2][x + left], ink, (x, y, size))
                self.assertEqual(rows[y + 16 + size // 2][x + left + size - 1], background, (x, y, size))

    def test_the_zoom_is_nearest_neighbour(self):
        # The 16 px render's edge sits at its pixel 8; zoomed 8 times, one column is pure red and the next pure
        # background, with no blended column between (a smooth zoom would blend them).
        _, (_, _, rows) = self.sheet()
        self.assertEqual(rows[80][320 + 63], RED)
        self.assertEqual(rows[80][320 + 64], LIGHT)

    def test_it_writes_where_it_is_told(self):
        target = os.path.join(self.out, "sheets", "round-1.png")
        path, (width, height, _) = self.sheet(target)
        self.assertEqual((path, width, height), (target, 1216, 320))


BLUE = (37, 99, 235, 255)


class CaptureTest(ToolCase):
    def capture(self, *args, page="card.html", env=None):
        if not shutil.which("node"):
            self.skipTest("missing tool: node")
        out = os.path.join(self.out, "shot.png")
        r = run("node", os.path.join(SCRIPTS, "capture.js"), os.path.join(FIXTURES, page), out, *args, env=env)
        return r if env else (self.ran(r), read_png(out))[1]

    def test_an_element_is_captured_at_2x_on_a_transparent_background(self):
        width, height, rows = self.capture("#card")
        self.assertEqual((width, height), (200, 100))
        self.assertEqual(rows[50][100], BLUE)
        self.assertEqual(rows[0][0][3], 0)  # the round corner shows the page, which has no background

    def test_without_a_selector_it_captures_the_page_at_2x(self):
        width, height, rows = self.capture()
        self.assertEqual((width, height), (1600, 1200))  # the 800 x 600 viewport
        self.assertEqual(rows[50][100], BLUE)
        self.assertEqual(rows[600][800][3], 0)

    def test_a_page_taller_than_the_viewport_is_captured_whole(self):
        width, height, rows = self.capture(page="tall.html")
        self.assertEqual((width, height), (1600, 2000))
        self.assertEqual(rows[1990][100], BLUE)

    def test_without_playwright_it_exits_3_and_names_it(self):
        r = self.capture(env={**os.environ, "LOCALAPPDATA": self.out})
        self.assertEqual(r.returncode, MISSING_TOOL, r.stderr)
        self.assertIn("Playwright", r.stderr)


class ContrastTest(unittest.TestCase):
    def test_known_ratios_in_either_order_and_either_hex_form(self):
        # WCAG 2.x's own reference points: black on white is the maximum, #767676 is the lightest grey passing 4.5:1 on
        # white, and #777777 the first to fail it.
        for fg, bg, ratio in (("#000000", "#ffffff", "21.00:1"), ("#fff", "#000", "21.00:1"),
                              ("#767676", "#ffffff", "4.54:1"), ("#ffffff", "#777777", "4.48:1"),
                              ("#2563eb", "#2563eb", "1.00:1")):
            r = python("contrast.py", fg, bg)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), ratio, (fg, bg))

    def test_a_colour_that_is_not_hex_is_refused(self):
        r = python("contrast.py", "blue", "#ffffff")
        self.assertEqual(r.returncode, 2)
        self.assertIn("blue", r.stderr)


PHOTOSHOP = os.path.join(ROOT, "skills", "designer-photoshop", "scripts", "photoshop.ps1")
OPT_IN = "DESIGNER_PHOTOSHOP_TESTS"  # the one switch that lets a test start Photoshop
REFUSED = 2  # the wrapper's exit code for a usage error or a refused path, given before Photoshop is looked for
NO_ANSWER = 4  # its exit code for a call abandoned at its timeout


def photoshop(*args):
    """Run the designer-photoshop wrapper as the designer does, or None when pwsh is missing."""
    pwsh = shutil.which("pwsh")
    if not pwsh:
        return None
    return run(pwsh, "-NoProfile", "-File", PHOTOSHOP, *args, timeout=600)  # a cold start took 27 s on 2026-12-04


def jpeg_size(path):
    """(width, height) from a JPEG's start-of-frame marker."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:2] == b"\xff\xd8", path
    pos = 2
    while pos < len(data):
        marker, length = data[pos + 1], struct.unpack(">H", data[pos + 2:pos + 4])[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
            return width, height
        pos += 2 + length
    raise AssertionError("no frame in %s" % path)


def fingerprint(path):
    """A file's content hash and modification time: both stay put when nothing writes to it."""
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest(), os.stat(path).st_mtime_ns


class WrapperCase(ToolCase):
    def ps(self, *args):
        r = photoshop(*args)
        if r is None:
            self.skipTest("missing tool: pwsh")
        return r


class PhotoshopRefusalTest(WrapperCase):
    """What the wrapper settles before it looks for Photoshop, so these run in every suite and start nothing."""

    def source(self, name):
        path = os.path.join(self.out, name)
        with open(path, "wb") as f:
            f.write(b"not a real picture")
        return path

    def test_a_preview_over_its_source_is_refused(self):
        # The duplicates-only rule: a source picture is never written over (#195).
        photo = self.source("photo.jpg")
        r = self.ps("preview", photo, photo)
        self.assertEqual(r.returncode, REFUSED, r.stderr)
        self.assertIn("refused", r.stderr)
        self.assertEqual(fingerprint(photo)[0], hashlib.sha256(b"not a real picture").hexdigest())

    def test_an_export_whose_file_would_be_its_source_is_refused(self):
        icon = self.source("icon-512.png")
        r = self.ps("export", icon, self.out, "1024,512", "icon")
        self.assertEqual(r.returncode, REFUSED, r.stderr)
        self.assertIn("refused", r.stderr)

    def test_a_missing_source_or_a_bad_size_is_a_usage_error(self):
        for args in (("preview", os.path.join(self.out, "none.psd"), os.path.join(self.out, "p.jpg")),
                     ("preview", self.source("a.psd"), os.path.join(self.out, "p.png")),  # a preview is a JPEG
                     ("export", self.source("b.psd"), self.out, "large"),
                     ("paint",)):
            r = self.ps(*args)
            self.assertEqual(r.returncode, REFUSED, (args, r.stderr))
            self.assertTrue(r.stderr.strip(), args)


class PhotoshopTest(WrapperCase):
    """The wrapper's preview and export against a throwaway PSD in the newest Photoshop (#195). Opt-in: they start the
    user's Photoshop, or attach to their open one, and it takes focus. Run them with the variable set to 1."""

    def setUp(self):
        if os.environ.get(OPT_IN) != "1":
            self.skipTest("needs Photoshop, which it starts or attaches to: set %s=1 to run it" % OPT_IN)
        super().setUp()

    def ok(self, *args):
        """The script's result, or a skip that names the missing Photoshop."""
        return json.loads(self.ran(self.ps(*args))[-1])["result"]

    def documents(self):
        return int(self.ran(self.ps("run", os.path.join(FIXTURES, "documents.jsx")))[-1])

    def document(self):
        """A throwaway layered PSD, 1600 x 1000, transparent outside its panel."""
        psd = os.path.join(self.out, "designer test.psd")
        self.ok("run", os.path.join(FIXTURES, "make-test-psd.jsx"), psd)
        self.assertTrue(os.path.isfile(psd))
        return psd

    def test_find_names_the_newest_versioned_progid_and_its_exe(self):
        found = json.loads(self.ran(self.ps("find"))[-1])
        self.assertRegex(found["ProgId"], r"^Photoshop\.Application\.\d+$")  # the bare key can be missing
        self.assertTrue(os.path.isfile(found["Exe"]), found)

    def test_a_preview_is_a_small_jpeg_from_a_duplicate_and_the_source_stays_untouched(self):
        psd = self.document()
        before, open_before = fingerprint(psd), self.documents()
        jpeg = os.path.join(self.out, "preview.jpg")
        self.assertEqual(self.ok("preview", psd, jpeg)["height"], 500)
        self.assertEqual(jpeg_size(jpeg), (800, 500))  # the 800 px default long edge
        small = os.path.join(self.out, "small.jpg")
        self.ok("preview", psd, small, "200")
        self.assertEqual(jpeg_size(small), (200, 125))
        self.assertEqual(fingerprint(psd), before)
        self.assertEqual(self.documents(), open_before)  # each duplicate, and the source it opened, closed again

    def test_an_export_writes_each_size_with_real_alpha_under_its_exact_name(self):
        psd = self.document()
        before, open_before = fingerprint(psd), self.documents()
        folder = os.path.join(self.out, "png")
        files = self.ok("export", psd, folder, "1024,512,180", "designer icon")["files"]
        self.assertEqual(len(files), 3)
        # Save for Web turns a space into '-', so the wrapper exports to a temporary name and renames it.
        self.assertEqual(sorted(os.listdir(folder)), ["designer icon-1024.png", "designer icon-180.png",
                                                      "designer icon-512.png"])
        for size, (width, height) in ((1024, (1024, 640)), (512, (512, 320)), (180, (180, 113))):
            w, h, rows = read_png(os.path.join(folder, "designer icon-%d.png" % size))
            self.assertEqual((w, h), (width, height))
            self.assertEqual(rows[0][0][3], 0, size)  # outside the panel: transparent
            self.assertEqual(rows[h // 2][w // 2][3], 255, size)  # inside it: opaque
        self.assertEqual(fingerprint(psd), before)
        self.assertEqual(self.documents(), open_before)

    def test_a_call_that_outlasts_its_timeout_is_abandoned(self):
        # A modal dialog hangs a COM call with no timeout of its own; a 15 s script stands in for one here.
        self.ran(self.ps("run", os.path.join(FIXTURES, "sleep.jsx"), "1"))  # Photoshop started, so 5 s is the call's
        started = time.monotonic()
        r = self.ps("run", os.path.join(FIXTURES, "sleep.jsx"), "30000", "-TimeoutSec", "5")
        self.assertEqual(r.returncode, NO_ANSWER, r.stderr)
        self.assertIn("did not answer within 5 s", r.stderr)
        self.assertLess(time.monotonic() - started, 25)  # back well before the 30 s script ends


class PhotoshopOptInTest(unittest.TestCase):
    def test_without_the_opt_in_every_photoshop_case_skips_naming_the_variable(self):
        # The user's decision of 2026-12-04: a plain suite run never starts Photoshop, which takes focus on a PC the user
        # games on and would attach to their own open session. The wrapper is stubbed to fail, so a broken gate fails
        # this test instead of starting Photoshop.
        env = {k: v for k, v in os.environ.items() if k != OPT_IN}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(__name__ + ".photoshop", side_effect=AssertionError):
            result = unittest.TestResult()
            unittest.TestLoader().loadTestsFromTestCase(PhotoshopTest).run(result)
        self.assertGreater(result.testsRun, 0)
        self.assertEqual((result.errors, result.failures), ([], []))
        self.assertEqual(len(result.skipped), result.testsRun)
        for _, reason in result.skipped:
            self.assertIn(OPT_IN + "=1", reason)
            self.assertIn("Photoshop", reason)


if __name__ == "__main__":
    unittest.main()
