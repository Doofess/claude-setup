"""The designer skills' scripts (spec #182), each run as a command on fixtures and judged by what it writes:
`designer:loop`'s (#191) PNGs' sizes and pixels, the review sheet's dimensions, the capture's scale and alpha, the
contrast ratio, a trace's viewBox, an optimised SVG's ids and render, a cut-out's alpha; `designer:taste`'s (#537) path of the
notes in a scratch home; `designer:photoshop`'s (#195) preview and export of a throwaway PSD. A script that cannot find its tool
exits 3 and names it on stderr; its case then skips with that line. The Photoshop cases run only with
DESIGNER_PHOTOSHOP_TESTS=1, so a plain run never starts Photoshop (the user's decision of 2026-12-04), and the cut-out's
model case only with DESIGNER_CUTOUT_TESTS=1, so a plain run never loads every CPU with it (#507)."""
import ctypes
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Why: the shared helpers sit beside this file
from support import png_bytes, png_size, read_png

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, "plugins", "designer", "skills")  # the designer plugin's (#290)
SCRIPTS = os.path.join(SKILLS, "loop", "scripts")
FIXTURES = os.path.join(ROOT, "tests", "fixtures", "designer")
MISSING_TOOL = 3  # the scripts' exit code for "my tool is not installed"


def run(*command, env=None, timeout=120):
    return subprocess.run(list(command), capture_output=True, text=True, encoding="utf-8", timeout=timeout, env=env)


def python(script, *args, env=None):
    return run(sys.executable, os.path.join(SCRIPTS, script), *args, env=env)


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


def close(colour, target, tolerance=8):
    return all(abs(a - b) <= tolerance for a, b in zip(colour, target))


def root_tag(svg_path):
    with open(svg_path, encoding="utf-8") as f:
        text = f.read()
    return re.search(r"<svg\b[^>]*>", text).group(0), text


class TraceTest(ToolCase):
    def test_a_raster_traces_to_an_svg_that_scales(self):
        # disc.png: a red disc on white, 128 px. vtracer writes a fixed width and height with no viewBox; the trace
        # comes back with a viewBox and no fixed size, as every mark is drawn.
        out = os.path.join(self.out, "disc.svg")
        self.assertEqual(self.ran(python("trace.py", os.path.join(FIXTURES, "disc.png"), out)), [out])
        root, text = root_tag(out)
        self.assertIn('viewBox="0 0 128 128"', root)
        self.assertNotRegex(root, r"\s(width|height)=")
        fills = [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in re.findall(r'fill="#([0-9A-Fa-f]{6})"', text)]
        self.assertTrue([f for f in fills if close(f, RED[:3])], fills)  # the disc, give or take a trace's rounding

    def test_without_vtracer_it_exits_3_and_names_it(self):
        env = {**os.environ, "PATH": "", "LOCALAPPDATA": self.out}
        r = python("trace.py", os.path.join(FIXTURES, "disc.png"), os.path.join(self.out, "disc.svg"), env=env)
        self.assertEqual(r.returncode, MISSING_TOOL, r.stderr)
        self.assertIn("vtracer", r.stderr)


class OptimizeTest(ToolCase):
    def test_it_shrinks_the_svg_and_keeps_its_viewbox_ids_and_render(self):
        # editor.svg carries an editor's comment, a gradient and a symbol reached by id, and a named group.
        source, out = os.path.join(FIXTURES, "editor.svg"), os.path.join(self.out, "editor.min.svg")
        self.assertEqual(self.ran(python("optimize.py", source, out)), [out])
        root, text = root_tag(out)
        self.assertIn('viewBox="0 0 64 64"', root)
        for name in ("grad", "dot", "mark"):
            self.assertRegex(text, r'\bid="%s"' % name)
        self.assertNotIn("<!--", text)
        self.assertLess(os.path.getsize(out), os.path.getsize(source))
        before = self.ran(python("render.py", source, os.path.join(self.out, "before"), "64"))
        after = self.ran(python("render.py", out, os.path.join(self.out, "after"), "64"))
        self.assertEqual(read_png(after[0]), read_png(before[0]))

    def test_without_svgo_it_exits_3_and_names_it(self):
        env = {**os.environ, "PATH": "", "APPDATA": self.out}
        r = python("optimize.py", os.path.join(FIXTURES, "editor.svg"), os.path.join(self.out, "e.svg"), env=env)
        self.assertEqual(r.returncode, MISSING_TOOL, r.stderr)
        self.assertIn("svgo", r.stderr)


def rembg_model():
    """Whether rembg's birefnet-general model is on this PC: without it the first run downloads 928 MB."""
    homes = [os.environ.get("U2NET_HOME", ""), os.path.expanduser(os.path.join("~", ".rembg")),
             os.path.expanduser(os.path.join("~", ".u2net"))]
    return any(os.path.isfile(os.path.join(home, *parts)) for home in homes if home
               for parts in (("birefnet-general.onnx",), ("models", "birefnet-general", "birefnet-general.onnx")))


CUTOUT_OPT_IN = "DESIGNER_CUTOUT_TESTS"  # the one switch that lets a test run rembg's model


class CutoutTest(ToolCase):
    def test_the_background_comes_off_and_the_subject_stays(self):
        if os.environ.get(CUTOUT_OPT_IN) != "1":
            self.skipTest("runs rembg's model, which loads every CPU: set %s=1 to run it" % CUTOUT_OPT_IN)
        if not rembg_model():
            self.skipTest("missing tool: rembg's birefnet-general model (928 MB, fetched on its first real use)")
        out = os.path.join(self.out, "disc-cut.png")
        self.assertEqual(self.ran(run(sys.executable, os.path.join(SCRIPTS, "cutout.py"),
                                      os.path.join(FIXTURES, "disc.png"), out, timeout=600)), [out])
        width, height, rows = read_png(out)
        self.assertEqual((width, height), (128, 128))
        self.assertEqual(rows[2][2][3], 0)  # the white background is gone
        self.assertTrue(close(rows[64][64], RED), rows[64][64])  # the red disc is not

    def test_without_rembg_it_exits_3_and_names_it(self):
        env = {**os.environ, "PATH": ""}  # no py launcher
        r = python("cutout.py", os.path.join(FIXTURES, "disc.png"), os.path.join(self.out, "cut.png"), env=env)
        self.assertEqual(r.returncode, MISSING_TOOL, r.stderr)
        self.assertIn("rembg", r.stderr)

    def test_without_the_opt_in_the_model_case_skips_naming_the_variable(self):
        # #507 (spec #500, story 19): the model's inference loads every CPU, so a plain run skips it. The scripts' runs
        # are stubbed to fail, so a broken gate fails this test instead of starting the model.
        env = {k: v for k, v in os.environ.items() if k != CUTOUT_OPT_IN}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch(__name__ + ".run", side_effect=AssertionError):
            result = unittest.TestResult()
            CutoutTest("test_the_background_comes_off_and_the_subject_stays").run(result)
        self.assertEqual((result.testsRun, result.errors, result.failures), (1, [], []))
        (_, reason), = result.skipped
        self.assertIn(CUTOUT_OPT_IN + "=1", reason)


class SetupCase(ToolCase):
    """A scratch home (self.out), never the real one: the per-PC config and OneDrive as each case leaves them (#537)."""

    def env(self, onedrive=None, **more):
        # Dropped whatever its case: Windows names it ONEDRIVE here, and the real one would come through beside ours.
        real = {k: v for k, v in os.environ.items() if k.upper() not in ("ONEDRIVE", "HOME", "USERPROFILE")}
        return {**real, "HOME": self.out, "USERPROFILE": self.out, **({"OneDrive": onedrive} if onedrive else {}), **more}

    def config(self, text):
        os.makedirs(os.path.join(self.out, ".claude"), exist_ok=True)
        with open(os.path.join(self.out, ".claude", "claude-setup.json"), "w", encoding="utf-8") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))

    def folder(self, *parts):
        path = os.path.join(self.out, *parts)
        os.makedirs(path)
        return path


class NotesTest(SetupCase):
    """`designer:taste`'s notes.py: where this PC's taste notes are, or why the session goes on without them."""

    def notes(self, **env):
        return run(sys.executable, os.path.join(SKILLS, "taste", "scripts", "notes.py"), env=self.env(**env))

    def test_a_moved_pc_reads_the_configs_synced_folder(self):
        synced, notes = os.path.join(self.out, "Sync", "Claude"), self.folder("Sync", "Claude", "designer")
        self.folder("OneDrive", "Claude", "designer")  # where they were: read by nothing once the PC has moved
        self.config({"syncedFolder": synced})
        r = self.notes(onedrive=os.path.join(self.out, "OneDrive"))
        self.assertEqual((r.returncode, r.stdout.splitlines()), (0, [os.path.join(notes, "taste.md")]), r.stderr)

    def test_a_pc_that_has_not_moved_reads_where_install_ps1_put_them(self):
        notes = self.folder("OneDrive", "Claude", "designer")
        r = self.notes(onedrive=os.path.join(self.out, "OneDrive"))
        self.assertEqual((r.returncode, r.stdout.splitlines()), (0, [os.path.join(notes, "taste.md")]), r.stderr)

    def without(self, *said, **env):
        """The run prints no path and says why in one line, which holds each of said."""
        r = self.notes(**env)
        self.assertEqual((r.returncode, r.stdout), (1, ""), r.stderr)
        self.assertEqual(len(r.stderr.splitlines()), 1, r.stderr)
        for word in said:
            self.assertIn(word, r.stderr)

    def test_with_no_synced_folder_the_session_goes_on_without_them(self):
        # The person's no counts on a PC whose OneDrive still holds the old notes.
        self.folder("OneDrive", "Claude", "designer")
        self.config({"syncedFolder": None})
        self.without("no synced folder", onedrive=os.path.join(self.out, "OneDrive"))

    def test_a_synced_folder_never_chosen_names_the_new_installer(self):
        self.config({"projectsFolder": self.out})
        self.without("install.py")

    def test_a_folder_that_is_not_there_names_the_installer_in_charge_and_is_not_made(self):
        self.without("install.ps1")
        self.without("install.ps1", onedrive=self.folder("OneDrive"))
        self.config({"syncedFolder": os.path.join(self.out, "Sync")})
        self.without("install.py")
        self.assertEqual(sorted(os.listdir(self.out)), [".claude", "OneDrive"])

    def test_a_config_it_cannot_use_is_named_and_nothing_is_guessed(self):
        self.folder("OneDrive", "Claude", "designer")
        for text in ("{", "[]", {"syncedFolder": 3}, {"syncedFolder": "Sync"}):
            with self.subTest(text):
                self.config(text)
                self.without("claude-setup.json", onedrive=os.path.join(self.out, "OneDrive"))


class InstallerInChargeTest(SetupCase):
    """A script that lacks its tool names the installer in charge of the PC: the new one where there is a config, as
    #512 says, install.ps1 where there is none."""

    def test_a_missing_tool_names_it(self):
        svg, png = os.path.join(FIXTURES, "mark.svg"), os.path.join(FIXTURES, "disc.png")
        scripts = {"render.py": (svg, self.out), "sheet.py": (svg,), "trace.py": (png, "x.svg"),
                   "optimize.py": (svg, "x.svg"), "cutout.py": (png, "x.png"),
                   "capture.js": (os.path.join(FIXTURES, "card.html"), "x.png")}
        # No PATH and empty app data folders: nowhere a tool could be. node and Python run by their full paths.
        env = self.env(PATH="", LOCALAPPDATA=self.out, APPDATA=self.out)
        for in_charge, other in (("install.ps1", "install.py"), ("install.py", "install.ps1")):
            if in_charge == "install.py":
                self.config({})
            for script, args in scripts.items():
                with self.subTest(script, in_charge=in_charge):
                    engine = shutil.which("node") if script.endswith(".js") else sys.executable
                    if not engine:
                        self.skipTest("missing tool: node")
                    r = run(engine, os.path.join(SCRIPTS, script), *args, env=env)
                    self.assertEqual(r.returncode, MISSING_TOOL, r.stderr)
                    self.assertRegex(r.stderr, r"\b%s\b" % re.escape(in_charge))
                    self.assertNotRegex(r.stderr, r"\b%s\b" % re.escape(other))


PHOTOSHOP = os.path.join(SKILLS, "photoshop", "scripts", "photoshop.ps1")
OPT_IN = "DESIGNER_PHOTOSHOP_TESTS"  # the one switch that lets a test start Photoshop
REFUSED = 2  # the wrapper's exit code for a usage error or a refused path, given before Photoshop is looked for
NO_ANSWER = 4  # its exit code for a call abandoned at its timeout


def photoshop(*args):
    """Run the designer:photoshop wrapper as the designer does, or None when pwsh is missing."""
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


def path_forms(path):
    """(short, long) forms of an existing path, as Windows names it: the 8.3 form and the full names."""
    buffer = ctypes.create_unicode_buffer(32768)
    forms = []
    for convert in (ctypes.windll.kernel32.GetShortPathNameW, ctypes.windll.kernel32.GetLongPathNameW):
        if not convert(path, buffer, len(buffer)):
            raise OSError("cannot convert %s" % path)
        forms.append(buffer.value)
    return tuple(forms)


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

    @unittest.skipUnless(os.name == "nt", "needs Windows' 8.3 short names")
    def test_an_output_naming_its_source_in_another_form_is_refused(self):
        # #204 review: an 8.3 short form and its long form name one file. Written with its fix and never run red: past
        # a missing refusal, the wrapper starts Photoshop.
        folder = os.path.join(self.out, "long folder name")
        os.makedirs(folder)
        short, long = path_forms(self.source(os.path.join("long folder name", "designer photo.jpg")))
        if short == long:
            self.skipTest("no 8.3 names on this volume")
        icon = path_forms(self.source(os.path.join("long folder name", "icon-512.png")))[1]
        for args in (("preview", short, long), ("preview", long, short.lower()),
                     ("export", icon, path_forms(folder)[0], "512", "icon")):
            r = self.ps(*args)
            self.assertEqual(r.returncode, REFUSED, (args, r.stderr))
            self.assertIn("refused", r.stderr)
        self.assertEqual(fingerprint(long)[0], hashlib.sha256(b"not a real picture").hexdigest())

    def test_a_size_with_a_leading_zero_is_checked_as_the_number_it_writes(self):
        # The export reads 0512 as 512, so icon-512.png is the file it would write. Written with its fix and never run
        # red, as above.
        icon = self.source("icon-512.png")
        r = self.ps("export", icon, self.out, "0512", "icon")
        self.assertEqual(r.returncode, REFUSED, r.stderr)
        self.assertIn("refused", r.stderr)

    def test_an_export_leaves_a_file_where_it_writes_its_temporary_one(self):
        # #204 review: Save for Web writes each size to sfw-tmp-<px>.png first, and a file of that name was deleted.
        # Written with its fix and never run red, as above.
        source, folder = self.source("b.psd"), os.path.join(self.out, "png")
        os.makedirs(folder)
        tmp = os.path.join(folder, "sfw-tmp-512.png")
        with open(tmp, "wb") as f:
            f.write(b"the user's own file")
        for sizes in ("512", "1024,0512"):
            r = self.ps("export", source, folder, sizes)
            self.assertEqual(r.returncode, REFUSED, (sizes, r.stderr))
            self.assertIn("refused", r.stderr)
        self.assertEqual(fingerprint(tmp)[0], hashlib.sha256(b"the user's own file").hexdigest())

    def test_a_missing_source_or_a_bad_size_is_a_usage_error(self):
        for args in (("preview", os.path.join(self.out, "none.psd"), os.path.join(self.out, "p.jpg")),
                     ("preview", self.source("a.psd"), os.path.join(self.out, "p.png")),  # a preview is a JPEG
                     ("export", self.source("b.psd"), self.out, "large"),
                     ("paint",)):
            r = self.ps(*args)
            self.assertEqual(r.returncode, REFUSED, (args, r.stderr))
            self.assertTrue(r.stderr.strip(), args)


class GuardedChildTest(WrapperCase):
    """The child pwsh every Photoshop call runs in (PsCom.ps1's Invoke-PsChild), given stand-in scripts: no Photoshop."""

    def child(self, script, timeout=60):
        """What Invoke-PsChild returned, or `threw: <exception type>: <message>`."""
        call = ("$ErrorActionPreference = 'Stop'; . $env:PSCOM_LIB; "
                "try { Invoke-PsChild -Script $env:PSCOM_CHILD -TimeoutSec %d } "
                "catch { 'threw: ' + $_.Exception.GetType().Name + ': ' + $_.Exception.Message }" % timeout)
        lib = os.path.join(os.path.dirname(PHOTOSHOP), "PsCom.ps1")
        pwsh = shutil.which("pwsh")
        if not pwsh:
            self.skipTest("missing tool: pwsh")
        r = run(pwsh, "-NoProfile", "-NonInteractive", "-Command", call,
                env={**os.environ, "PSCOM_LIB": lib, "PSCOM_CHILD": script})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_a_child_that_dies_silently_is_reported_by_its_exit_code(self):
        # #204 review: a crashed child left no stderr, and throwing its empty text read as "ScriptHalted".
        self.assertEqual(self.child("exit 1"), "threw: RuntimeException: child pwsh exited 1")

    def test_a_child_that_fails_is_reported_by_its_exit_code_and_its_stderr(self):
        self.assertEqual(self.child("[Console]::Error.Write(' no licence '); exit 3"),
                         "threw: RuntimeException: child pwsh exited 3: no licence")

    def test_a_child_that_succeeds_returns_its_stdout(self):
        self.assertEqual(self.child("[Console]::Out.Write('{\"ok\":true}')"), '{"ok":true}')

    def test_a_child_that_outlasts_its_timeout_is_ended_with_a_timeout(self):
        # The wrapper turns a TimeoutException into exit 4 and Photoshop's window list.
        started = time.monotonic()
        self.assertEqual(self.child("Start-Sleep -Seconds 60", timeout=3),
                         "threw: TimeoutException: the child pwsh did not answer within 3 s")
        self.assertLess(time.monotonic() - started, 30)


LIB = os.path.join(os.path.dirname(PHOTOSHOP), "lib.jsxinc")
# Runs lib.jsxinc's saveForWebAs under node against stand-ins for ExtendScript's File and a duplicate, on an in-memory
# folder /out. JSX_CASE: {disk: {name: content}, locked: [names whose remove fails, as a file open in a viewer],
# renameFails, exportFails (after writing part of the file)}. Prints {error, disk}.
SAVE_FOR_WEB_AS = r"""
const fs = require('node:fs'), vm = require('node:vm');
const c = JSON.parse(process.env.JSX_CASE), disk = {};
for (const [name, content] of Object.entries(c.disk)) disk['/out/' + name] = content;
const locked = (c.locked || []).map((name) => '/out/' + name);
class File {
    constructor(path) { this.fsName = path; }
    get exists() { return this.fsName in disk; }
    remove() {
        if (!(this.fsName in disk) || locked.includes(this.fsName)) return false;
        delete disk[this.fsName];
        return true;
    }
    rename(name) {  // as ExtendScript's: false when it fails, and the object names the new file when it works
        const to = this.fsName.slice(0, this.fsName.lastIndexOf('/') + 1) + name;
        if (c.renameFails || to in disk || !(this.fsName in disk)) return false;
        disk[to] = disk[this.fsName];
        delete disk[this.fsName];
        this.fsName = to;
        return true;
    }
}
const dup = {
    exportDocument(file, type, opts) {
        if (type !== 'SAVEFORWEB' || opts !== 'png24') throw new Error('not a Save for Web export');
        disk[file.fsName] = c.exportFails ? 'part' : 'new';
        if (c.exportFails) throw new Error('Save for Web failed');
    },
};
const box = { File, dup, folder: { fsName: '/out' }, ExportType: { SAVEFORWEB: 'SAVEFORWEB' }, out: {} };
vm.runInNewContext(fs.readFileSync(process.env.JSX_LIB, 'utf8') +
    '\ntry { out.file = saveForWebAs(dup, folder, "icon-512.png", "png24", "sfw-tmp-512.png").fsName; }' +
    '\ncatch (e) { out.error = String(e); }', box);
const left = {};
for (const [path, content] of Object.entries(disk)) left[path.slice('/out/'.length)] = content;
console.log(JSON.stringify({ file: box.out.file || null, error: box.out.error || null, disk: left }));
"""


class SaveForWebAsTest(ToolCase):
    """lib.jsxinc's saveForWebAs, the export's write to an exact name, under node with stand-ins for ExtendScript's
    File and a duplicate: no Photoshop. Save for Web writes sfw-tmp-<px>.png first, which the export then renames."""

    def export(self, disk, **case):
        """{file, error, disk} after one export of icon-512.png into a folder holding disk."""
        node = shutil.which("node")
        if not node:
            self.skipTest("missing tool: node")
        r = run(node, "-e", SAVE_FOR_WEB_AS,
                env={**os.environ, "JSX_LIB": LIB, "JSX_CASE": json.dumps({"disk": disk, **case})})
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_an_export_replaces_the_file_of_its_name(self):
        self.assertEqual(self.export({"icon-512.png": "old"}),
                         {"file": "/out/icon-512.png", "error": None, "disk": {"icon-512.png": "new"}})

    def test_a_temporary_file_it_did_not_write_is_refused_and_kept(self):
        out = self.export({"sfw-tmp-512.png": "the user's own file"})
        self.assertIn("Refused", out["error"])
        self.assertEqual(out["disk"], {"sfw-tmp-512.png": "the user's own file"})

    def test_an_old_file_it_cannot_replace_leaves_no_temporary_file(self):
        # #204 review: the temporary file stayed, and every later export of that size into the folder was refused.
        out = self.export({"icon-512.png": "old"}, locked=["icon-512.png"])
        self.assertIn("Cannot replace", out["error"])
        self.assertEqual(out["disk"], {"icon-512.png": "old"})

    def test_a_failed_rename_or_save_for_web_leaves_no_temporary_file(self):
        # Both passed on the fix above when written.
        for case, error in (({"renameFails": True}, "Rename failed"), ({"exportFails": True}, "Save for Web failed")):
            out = self.export({}, **case)
            self.assertIn(error, out["error"], case)
            self.assertEqual(out["disk"], {}, case)

    def test_a_temporary_file_it_cannot_remove_is_named_in_the_error(self):
        out = self.export({"icon-512.png": "old"}, locked=["icon-512.png", "sfw-tmp-512.png"])
        self.assertIn("Cannot replace", out["error"])
        self.assertIn("delete /out/sfw-tmp-512.png by hand", out["error"])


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

    def test_an_export_that_cannot_replace_its_file_leaves_no_temporary_file(self):
        # #204 review: a size whose old PNG was open in a viewer left sfw-tmp-<px>.png behind, and the wrapper then
        # refused every export of that size into the folder. Written with its fix and never run red.
        psd, folder = self.document(), os.path.join(self.out, "png")
        self.ok("export", psd, folder, "512", "icon")
        old = os.path.join(folder, "icon-512.png")
        before = fingerprint(old)
        with open(old, "rb"):  # held open, as a viewer does: Python opens without delete sharing, so it cannot go
            r = self.ps("export", psd, folder, "512", "icon")
        if r.returncode == MISSING_TOOL:
            self.skipTest(r.stderr.strip())
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("Cannot replace", r.stderr)
        self.assertEqual(os.listdir(folder), ["icon-512.png"])
        self.assertEqual(fingerprint(old), before)
        self.assertEqual(self.ok("export", psd, folder, "512", "icon")["files"][0]["width"], 512)  # the way is clear

    def test_a_source_the_user_holds_open_stays_open_with_its_change_under_any_form_of_its_path(self):
        # #204 review: the source lookup missed the user's open copy under another spelling of its path, and app.open
        # handed that copy back, so it was closed unsaved after the preview.
        short, long = path_forms(self.document())
        held = os.path.join(FIXTURES, "held-document.jsx")
        layers = self.ok("run", held, "open", long)
        self.addCleanup(self.ps, "run", held, "close", long)
        open_before = self.documents()
        for n, form in enumerate((long.upper(), short)):
            self.ok("preview", form, os.path.join(self.out, "preview-%d.jpg" % n))
            self.assertEqual(self.documents(), open_before, form)
            self.assertEqual(self.ok("run", held, "layers", long), layers, form)  # the unsaved layer is still there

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


# The `designer:app-icons` skill's scripts (ticket #194): the composer, the export and its checker.
ICONS = os.path.join(SKILLS, "app-icons", "scripts")
GLYPH = os.path.join(FIXTURES, "glyph.svg")  # a white disc filling its viewBox
WHITE_INK = (255, 255, 255, 255)


def icons(script, *args, env=None):
    return run(sys.executable, os.path.join(ICONS, script), *args, env=env)


class ComposeTest(ToolCase):
    def composed(self, variant, background="#2563eb", glyph=GLYPH):
        out = os.path.join(self.out, variant + ".svg")
        r = icons("compose.py", glyph, background, variant, out)
        self.assertEqual(r.returncode, 0, r.stderr)
        png = self.ran(python("render.py", out, self.out, "64"))[0]
        return read_png(png)[2]

    def test_the_glyph_fills_the_safe_zone_on_a_full_bleed_background(self):
        # Apple's safe zone, as the old app-icon skill kept it: a centred circle of radius 400 in 1024, 25 px of 64.
        rows = self.composed("full")
        self.assertEqual(rows[32][32], WHITE_INK)
        self.assertEqual(rows[8][32], WHITE_INK)  # 23.5 px from the centre: inside the disc
        self.assertEqual(rows[5][32], BLUE)  # 26.5 px: the background
        self.assertEqual(rows[0][0], BLUE)  # full bleed: the corners too

    def test_a_desktop_plate_leaves_the_canvas_corners_clear(self):
        rows = self.composed("plate")
        self.assertEqual((rows[32][32], rows[12][12]), (WHITE_INK, BLUE))  # the plate's corner, beside the disc
        self.assertEqual((rows[0][0], rows[32][3]), (CLEAR, CLEAR))

    def test_a_background_svg_and_the_glyph_keep_their_own_ids(self):
        # Both define `a`: one file holding both would draw one with the other's shape unless the ids are kept apart.
        def svg(name, shape):
            path = os.path.join(self.out, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><defs>%s</defs>'
                        '<use href="#a"/></svg>' % shape)
            return path
        rows = self.composed("full", background=svg("bg.svg", '<rect id="a" width="8" height="8" fill="#ff0000"/>'),
                             glyph=svg("disc.svg", '<circle id="a" cx="4" cy="4" r="4" fill="#ffffff"/>'))
        self.assertEqual((rows[32][32], rows[0][0], rows[5][32]), (WHITE_INK, RED, RED))

    def test_a_quoted_url_reference_still_reaches_its_gradient(self):
        # #204 review: the ids were prefixed but a quoted url('#g') was not, so the gradient went missing unreported.
        for fill in ("fill=\"url('#g')\"", "fill='url(\"#g\")'", 'fill="url( #g )"'):
            path = os.path.join(self.out, "gradient.svg")
            with open(path, "w", encoding="utf-8") as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><defs><linearGradient id="g">'
                        '<stop offset="0" stop-color="#ff0000"/><stop offset="1" stop-color="#ff0000"/>'
                        '</linearGradient></defs><circle cx="4" cy="4" r="4" %s/></svg>' % fill)
            self.assertEqual(self.composed("full", glyph=path)[32][32], RED, fill)


def ico_layers(path):
    """An .ico's layer sizes, in the file's order, from its directory (a width byte of 0 means 256)."""
    with open(path, "rb") as f:
        data = f.read()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1), path
    return [(data[6 + 16 * i] or 256, data[7 + 16 * i] or 256) for i in range(count)]


class ExportTest(ToolCase):
    def export(self, *platforms, background="#2563eb", glyph=GLYPH):
        return icons("export.py", glyph, background, self.out, *platforms)

    def listed(self, *platforms, **kwargs):
        """The export's own list of the files it wrote, relative to its folder, each one checked to exist."""
        paths = self.ran(self.export(*platforms, **kwargs))
        for path in paths:
            self.assertTrue(os.path.isfile(path), path)
        return {os.path.relpath(p, self.out).replace(os.sep, "/") for p in paths}

    def test_windows_gets_one_ico_with_every_layer_from_16_to_256(self):
        self.assertEqual(self.listed("windows"), {"windows/source/plate.svg", "windows/icon.ico"})
        sizes = (16, 20, 24, 32, 40, 48, 64, 256)  # the old app-icon skill's frames, a superset of Windows' minimum
        self.assertEqual(ico_layers(os.path.join(self.out, "windows", "icon.ico")), [(s, s) for s in sizes])

    def test_every_platform_gets_its_set_and_the_list_names_each_file(self):
        listed = self.listed("all")
        self.assertEqual({p.split("/")[0] for p in listed}, {"windows", "tauri", "electron", "android", "apple", "web"})
        on_disk = {os.path.relpath(os.path.join(d, n), self.out).replace(os.sep, "/")
                   for d, _, names in os.walk(self.out) for n in names}
        self.assertEqual(listed, on_disk)
        # Each platform's own numbers (the spec's sources, #182): a sample of sizes per set.
        for path, size in (("tauri/32x32.png", 32), ("tauri/128x128@2x.png", 256), ("tauri/icon.png", 512),
                           ("electron/icon.png", 1024), ("apple/icon-1024.png", 1024),
                           ("android/mipmap-xxxhdpi/ic_launcher_foreground.png", 432),  # 108 dp at 4x
                           ("android/mipmap-hdpi/ic_launcher.png", 72), ("android/playstore-icon.png", 512),
                           ("web/apple-touch-icon.png", 180), ("web/icon-192.png", 192),
                           ("web/icon-maskable-512.png", 512)):
            self.assertEqual(png_size(os.path.join(self.out, *path.split("/"))), (size, size), path)
        self.assertEqual(ico_layers(os.path.join(self.out, "tauri", "icon.ico"))[0], (32, 32))  # Tauri reads it first
        self.assertEqual(ico_layers(os.path.join(self.out, "web", "favicon.ico")), [(16, 16), (32, 32), (48, 48)])
        self.assertTrue(os.path.isfile(os.path.join(self.out, "apple", "layers", "1-background.svg")))
        self.assertTrue(os.path.isfile(os.path.join(self.out, "apple", "layers", "2-glyph.svg")))

    def test_apple_ships_flat_with_its_layers_apart_for_icon_composer(self):
        # The user's decision of 2026-12-04: a flat 1024 px image now, and numbered layers, back to front, ready for
        # Icon Composer once they have a Mac.
        self.listed("apple")
        layers = os.path.join(self.out, "apple", "layers")
        back = read_png(self.ran(python("render.py", os.path.join(layers, "1-background.svg"), self.out, "64"))[0])[2]
        front = read_png(self.ran(python("render.py", os.path.join(layers, "2-glyph.svg"), self.out, "64"))[0])[2]
        self.assertEqual((back[32][32], back[0][0]), (BLUE, BLUE))  # the background alone, full bleed
        self.assertEqual((front[32][32], front[0][0]), (WHITE_INK, CLEAR))  # the glyph alone

    def test_a_small_glyph_draws_every_size_up_to_32_px(self):
        # The old app-icon skill's small variant: fewer, thicker parts where 16 to 32 px would turn the glyph to mush.
        small = os.path.join(self.out, "small.svg")
        with open(small, "w", encoding="utf-8") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
                    '<circle cx="32" cy="32" r="32" fill="#ff0000"/></svg>')
        listed = self.listed("tauri", "--small", small)
        self.assertIn("tauri/source/plate-small.svg", listed)
        centre = {name: read_png(os.path.join(self.out, "tauri", name))[2] for name in ("32x32.png", "128x128.png")}
        self.assertEqual(centre["32x32.png"][16][16], RED)
        self.assertEqual(centre["128x128.png"][64][64], WHITE_INK)

    def test_an_export_without_a_small_glyph_leaves_no_small_source_from_an_earlier_one(self):
        # #204 review: the earlier run's plate-small.svg stayed, and the checker checked it as part of the new set.
        self.assertIn("windows/source/plate-small.svg", self.listed("windows", "--small", GLYPH))
        self.assertEqual(self.listed("windows"), {"windows/source/plate.svg", "windows/icon.ico"})
        on_disk = {os.path.relpath(os.path.join(d, n), self.out).replace(os.sep, "/")
                   for d, _, names in os.walk(self.out) for n in names}
        self.assertEqual(on_disk, {"windows/source/plate.svg", "windows/icon.ico"})

    def test_without_resvg_it_exits_3_and_names_it_before_writing(self):
        r = run(sys.executable, os.path.join(ICONS, "export.py"), GLYPH, "#2563eb", self.out, "apple",
                env={**os.environ, "PATH": "", "LOCALAPPDATA": self.out})
        self.assertEqual(r.returncode, MISSING_TOOL, r.stderr)
        self.assertIn("resvg", r.stderr)
        self.assertEqual(os.listdir(self.out), [])

    def test_off_path_it_takes_imagemagick_from_its_newest_install_folder_by_version_number(self):
        # 7.1.10 is newer than 7.1.9, though it sorts before it as text (#204 review).
        program_files = os.path.join(self.out, "Program Files")
        for version in ("7.1.9", "7.1.10"):
            folder = os.path.join(program_files, "ImageMagick-%s-Q16-HDRI" % version)
            os.makedirs(folder)
            with open(os.path.join(folder, "magick.exe"), "wb"):
                pass
        # Set inside the process: Windows resets a child's ProgramFiles to the real folder whatever its env says.
        lookup = ("import os, sys; os.environ['ProgramFiles'] = sys.argv[2]; sys.path.insert(0, sys.argv[1]); "
                  "import export; print(export.magick())")
        r = run(sys.executable, "-I", "-c", lookup, ICONS, program_files, env={**os.environ, "PATH": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(os.path.basename(os.path.dirname(r.stdout.strip())), "ImageMagick-7.1.10-Q16-HDRI")


class CheckTest(ToolCase):
    """The export checker, run as a command on a set the export wrote, then on that set with one fault in it."""

    def glyph(self, body):
        path = os.path.join(self.out, "glyph.svg")
        with open(path, "w", encoding="utf-8") as f:
            f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">%s</svg>' % body)
        return path

    def exported(self, platform, glyph=GLYPH):
        """The platform's folder, after an export that passed its check."""
        self.ran(icons("export.py", glyph, "#2563eb", self.out, platform))
        return os.path.join(self.out, platform)

    def failed(self, r):
        """A run that ran its tools and found a fault: exit 1, the report on stdout and stderr together."""
        if r.returncode == MISSING_TOOL:
            self.skipTest(r.stderr.strip())
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_a_glyph_with_live_text_fails_the_export_and_the_check(self):
        text = self.glyph('<text x="8" y="40" font-size="32" fill="#ffffff">Ab</text>')
        self.assertIn("<text>", self.failed(icons("export.py", text, "#2563eb", self.out, "windows")))
        report = self.failed(icons("check.py", "windows", os.path.join(self.out, "windows")))
        self.assertRegex(report, r"source/plate\.svg: .*<text>")

    def test_a_good_set_passes(self):
        folder = self.exported("apple")  # the disc touches the zone's circle; its layers hold no mask
        self.assertEqual(self.ran(icons("check.py", "apple", folder)), ["apple: all 4 files pass"])

    def test_a_glyph_past_the_safe_zone_fails(self):
        # A square filling its viewBox: its corners reach past the circle inscribed in it, so past the zone.
        square = self.glyph('<rect width="64" height="64" fill="#ffffff"/>')
        self.assertIn("safe zone", self.failed(icons("export.py", square, "#2563eb", self.out, "android")))
        report = self.failed(icons("check.py", "android", os.path.join(self.out, "android")))
        for source in ("source/adaptive.svg", "source/plate.svg", "source/full.svg"):
            self.assertRegex(report, re.escape(source) + ": .*safe zone")

    def test_a_small_glyph_past_the_safe_zone_fails(self):
        square = self.glyph('<rect width="64" height="64" fill="#ffffff"/>')
        report = self.failed(icons("export.py", GLYPH, "#2563eb", self.out, "windows", "--small", square))
        self.assertRegex(report, r"source/plate-small\.svg: .*safe zone")
        self.assertNotIn("source/plate.svg:", report)

    def test_an_ico_missing_a_layer_fails(self):
        folder = self.exported("windows")
        ico = os.path.join(folder, "icon.ico")
        with open(ico, "rb") as f:
            data = bytearray(f.read())
        data[4] -= 1  # the directory now counts one layer fewer: the 256 px layer is gone
        with open(ico, "wb") as f:
            f.write(data)
        self.assertEqual(ico_layers(ico)[-1], (64, 64))
        self.assertRegex(self.failed(icons("check.py", "windows", folder)), r"icon\.ico: .*256")

    def test_a_png_at_the_wrong_size_fails(self):
        folder = self.exported("web")
        shutil.copy(os.path.join(folder, "icon-192.png"), os.path.join(folder, "icon-512.png"))
        self.assertRegex(self.failed(icons("check.py", "web", folder)), r"icon-512\.png: .*192")

    def test_a_palette_or_16_bit_png_is_read_and_judged_by_its_alpha(self):
        # #204 review: oxipng and pngquant rewrite an icon as a palette PNG, and other tools write 16 bits a channel;
        # the checker failed both as unreadable. Each here fills apple's 1024 px icon, which must be opaque.
        folder = self.exported("apple")
        icon = os.path.join(folder, "icon-1024.png")
        red = b"\xff\x00\x00"
        for name, png, passes in (
                ("8-bit palette", png_bytes(1024, 8, 3, b"\x00" * 1024, plte=red), True),
                ("4-bit palette", png_bytes(1024, 4, 3, b"\x00" * 512, plte=red), True),
                ("palette, opaque tRNS", png_bytes(1024, 8, 3, b"\x00" * 1024, plte=red, trns=b"\xff"), True),
                ("palette, clear tRNS", png_bytes(1024, 8, 3, b"\x00" * 1024, plte=red, trns=b"\x00"), False),
                ("16-bit RGBA, opaque", png_bytes(1024, 16, 6, b"\xff\xff\x00\x00\x00\x00\xff\xff" * 1024), True),
                ("16-bit RGBA, nearly", png_bytes(1024, 16, 6, b"\xff\xff\x00\x00\x00\x00\xff\xfe" * 1024), False)):
            with open(icon, "wb") as f:
                f.write(png)
            r = icons("check.py", "apple", folder)
            if passes:
                self.assertEqual(self.ran(r), ["apple: all 4 files pass"], name)
            else:
                self.assertRegex(self.failed(r), r"icon-1024\.png: not opaque", name)

    def test_a_truncated_png_is_reported_unreadable(self):
        folder = self.exported("apple")
        icon = os.path.join(folder, "icon-1024.png")
        with open(icon, "rb") as f:
            data = f.read()
        for cut in (len(data) // 2, 20):  # inside the image data, and inside the header
            with open(icon, "wb") as f:
                f.write(data[:cut])
            report = self.failed(icons("check.py", "apple", folder))
            self.assertRegex(report, r"icon-1024\.png: unreadable", cut)
            self.assertNotIn("Traceback", report, cut)

    def test_an_apple_icon_with_transparency_fails(self):
        # Apple wants an opaque square, so a set with no background fails where it must be opaque.
        r = icons("export.py", GLYPH, "none", self.out, "apple")
        self.assertRegex(self.failed(r), r"icon-1024\.png: .*opaque")


if __name__ == "__main__":
    unittest.main()
