"""What installer/parts/designer_tools.py needs of a scratch PC (tests/installer_harness.py): each of the designer's tools
there already, so that an install has none to get, and no Photoshop. A test takes a command away with missing() of the
tools part's file, and npm brings svgo back from that one's store()."""
import json

# On PATH; Inkscape is in its folder alone, as on a real PC.
COMMANDS = ("resvg", "magick", "pastel", "svgo", "vtracer")

# Not seen run: npm's own default puts a global package's command in %APPDATA%\npm, where the owner's PC has svgo's. Where
# npm_config_prefix names a folder it goes there, as on GitHub's Windows.
NPM = """
import os, pathlib, shutil
if args == ["install", "-g", "svgo"]:
    folder = pathlib.Path(os.environ.get("npm_config_prefix") or pathlib.Path(os.environ["APPDATA"], "npm"))
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(pathlib.Path(%r, "store", "svgo.cmd"), folder)
elif args[:2] == ["install", "playwright"]:
    here = pathlib.Path.cwd()  # or the nearest folder above that is a package's or has packages
    root = next((folder for folder in (here, *here.parents)
                 if (folder / "package.json").exists() or (folder / "node_modules").exists()), here)
    for package in ("playwright", "playwright-core"):
        (root / "node_modules" / package).mkdir(parents=True, exist_ok=True)
        (root / "node_modules" / package / "package.json").write_text('{"version": "1.65.2"}')
else:
    sys.exit("the scratch PC's npm knows no " + " ".join(args))
"""

# Python's launcher, which starts the Python 3.13 in python()'s folder, with pip and what it installed in it. Told
# nothing else, it is Python's own install manager on a PC with no Python: asked to start one, that installs it (its
# documentation, 3.14).
PY = """
import os, pathlib
python = pathlib.Path(os.environ["LOCALAPPDATA"], "Programs/Python/Python313")
if args[0] != "-3.13":
    sys.exit("the scratch PC's py knows no " + " ".join(args))
if not python.exists():
    if os.environ.get("PYTHON_MANAGER_AUTOMATIC_INSTALL", "true") == "true":
        python.mkdir(parents=True)
    sys.exit("No runtime installed that matches 3.13")
rembg = python / "Lib/site-packages/rembg-2.0.88.dist-info"
if args[-4:] == ["-m", "pip", "install", "rembg[cpu,cli]"]:
    rembg.mkdir(parents=True)
elif args[-2] != "-c":
    sys.exit("the scratch PC's py knows no " + " ".join(args))
elif "rembg" in args[-1]:
    sys.exit(print("2.0.88") if rembg.exists() else "PackageNotFoundError")
"""

# Node, which loads Playwright from the folder it is given to ask where its Chromium is, and runs Playwright's own command.
NODE = """
import os, pathlib
playwright = pathlib.Path(args[2]) if args[0] == "-e" else pathlib.Path(args[0]).parent
if not all((playwright.with_name(name) / "package.json").exists() for name in ("playwright", "playwright-core")):
    sys.exit("Error: Cannot find module")
browsers = pathlib.Path(os.environ["LOCALAPPDATA"], "ms-playwright")
chromium, headless = browsers / "chromium-1255/chrome-win64/chrome.exe", browsers / "chromium_headless_shell-1255"
if args[0] == "-e":
    print("1.65.2")
    print(chromium)
elif args[1:] == ["install", "chromium", "--dry-run"]:
    for name, folder in (("Chrome for Testing", chromium.parents[1]), ("Chrome Headless Shell", headless)):
        print("%s 151.0 (playwright chromium v1255)\\n  Install location:    %s\\n  Download url:        https://x\\n" % (
            name, folder))
elif args[1:] == ["install", "chromium"] and pathlib.Path(args[0]).name == "cli.js":
    chromium.parent.mkdir(parents=True, exist_ok=True)
    chromium.write_text("a browser")
    headless.mkdir(exist_ok=True)
else:
    sys.exit("the scratch PC's node knows no " + " ".join(args))
"""

# reg, over the classes of a file: a key and its default value to a line. (Default) is in Windows' language on a real PC.
REG = """
import json, pathlib
classes = json.loads(pathlib.Path(%r, "classes.json").read_text("utf-8"))
if args[2:] == ["/f", "Photoshop.Application.", "/k"]:
    keys = [key for key in classes if key.startswith("Photoshop.Application.") and "\\\\" not in key]
    print("".join("\\r\\nHKEY_CLASSES_ROOT\\\\" + key for key in keys))
    print("End of search: %%d match(es) found." %% len(keys))
    sys.exit(not keys)
key = args[1].partition("\\\\")[2]
if args[2:] != ["/ve"] or key not in classes:
    sys.exit("ERROR: The system was unable to find the specified registry key or value.")
sys.stdout.buffer.write(("\\r\\nHKEY_CLASSES_ROOT\\\\%%s\\r\\n    (Standard)    REG_SZ    %%s\\r\\n\\r\\n" %% (
    key, classes[key])).encode("utf-8"))
"""


def photoshop(pc, version, server, under="CLSID"):
    """Have the scratch PC's registry name that Photoshop, beside those it has, by the command that starts it."""
    file, number = pc.folder / "classes.json", "{%s}" % version
    prog_id, places = "Photoshop.Application.%s" % version, ("CLSID", r"WOW6432Node\CLSID")
    classes = {**json.loads(file.read_text("utf-8")), prog_id: "", prog_id + ".1": "", prog_id + r"\CLSID": number,
               r"%s\%s\LocalServer32" % (under, number): str(server)}
    file.write_text(json.dumps(classes), "utf-8")
    for key in (prog_id + r"\CLSID", *(r"%s\%s\LocalServer32" % (place, number) for place in places)):
        pc.answer("reg", ["query", "HKCR\\" + key], REG % str(pc.folder))


def python(pc):
    return pc.home / "AppData/Local/Programs/Python/Python313"


def chromium(pc):
    return pc.home / "AppData/Local/ms-playwright/chromium-1255/chrome-win64/chrome.exe"


def headless(pc):
    return pc.home / "AppData/Local/ms-playwright/chromium_headless_shell-1255"


def prepare(pc):
    pc.choose(designer=True)
    pc.env["ProgramFiles"] = str(pc.home / "Program Files")
    pc.put("Program Files/Inkscape/bin/inkscape.com", "a program")
    pc.answer("py", (), PY)
    (python(pc) / "Lib/site-packages/rembg-2.0.88.dist-info").mkdir(parents=True)
    for command in COMMANDS:
        pc.answer(command, ["--version"], "print('1.0')")
    pc.answer("npm", (), NPM % str(pc.folder))
    pc.answer("node", (), NODE)
    (pc.folder / "classes.json").write_text("{}", "utf-8")
    pc.answer("reg", ["query", "HKCR"], REG % str(pc.folder))
    for package in ("playwright", "playwright-core"):
        pc.put("AppData/Local/designer-tools/node_modules/%s/package.json" % package, '{"version": "1.65.2"}')
    pc.put(chromium(pc).relative_to(pc.home).as_posix(), "a browser")
    headless(pc).mkdir()
