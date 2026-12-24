"""Helpers the test modules share, so a fix to one lands once (#507, spec #500 story 22). Its name does not start with
`test`, so discover never collects it. A test module puts its own folder on sys.path and imports it bare, which works
however the module runs: as `tests.<module>` from the root, as discover's `<module>`, or by its path."""
import importlib.util
import os
import re
import shutil
import struct
import sys
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def git_bash():
    """Git for Windows' bash (never WSL's bash.exe in System32), or bash elsewhere: the shell Claude Code runs a hook in,
    and the one setup-review's snapshot runs in."""
    if os.name != "nt":
        return shutil.which("bash")
    folder = os.path.dirname(os.path.realpath(shutil.which("git") or ""))
    for _ in range(3):
        candidate = os.path.join(folder, "bin", "bash.exe")
        if os.path.isfile(candidate):
            return candidate
        folder = os.path.dirname(folder)
    return None


def posix_shell():
    """A plain POSIX shell: /bin/sh (dash on Ubuntu), or on Windows the dash Git for Windows ships, if any."""
    path = "/bin/sh"
    if os.name == "nt":
        path = os.path.join(os.path.dirname(os.path.dirname(git_bash() or "")), "usr", "bin", "dash.exe")
    return path if os.path.isfile(path) else None


def hook_shells(case):
    """Each shell a hook's command must hold in, as (name, path): git_bash()'s, and a plain POSIX one, as Claude Code runs
    a hook through `sh -c` on macOS and Linux. One the PC lacks is a skip in the test `case` that names it (#518)."""
    for name, path, what in (("bash", git_bash(), "bash (Git Bash on Windows)"),
                             ("posix", posix_shell(), "a plain POSIX shell (/bin/sh, Git for Windows' dash.exe)")):
        if path:
            yield name, path
        else:
            with case.subTest(shell=name):
                case.skipTest("needs %s, which this PC lacks" % what)


def python_folder(folder, names, stub=()):
    """Fill folder, a PATH of its own for a hook's shell, with a fake for each Python name: it notes its name in the
    folder's `ran` file and runs this Python. One in stub fails as the Microsoft Store's `python3` does with no Python
    installed. Returns the folder."""
    os.makedirs(folder, exist_ok=True)
    for name in names:
        run = "exit 49" if name in stub else 'exec "%s" "$@"' % sys.executable.replace("\\", "/")
        path = write(folder, name, '#!/bin/sh\necho %s >> "%s/ran"\n%s\n' % (name, folder.replace("\\", "/"), run))
        os.chmod(path, 0o755)
    return folder


def pythons_ran(folder):
    """The names of python_folder's fakes that ran, in order."""
    path = os.path.join(folder, "ran")
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as f:
        return f.read().split()


def load(path, name):
    """The Python file at path, run as a module named name: a script that is no package's, or one this file must reach
    the same way whichever name the test module itself was imported under."""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write(folder, rel, text):
    """Write text, as UTF-8 and with its newlines as they are, to the file at rel (its parts split by /) under folder,
    making the folders it needs; returns its path."""
    path = os.path.join(folder, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return path


def front_and_body(text):
    """A markdown file's frontmatter (the lines between its opening `---` line and the next) and the body after it."""
    assert text.startswith("---\n") and "\n---\n" in text[4:], "no frontmatter: %r" % text[:80]
    front, body = text[4:].split("\n---\n", 1)
    return front, body


def top(front):
    """The frontmatter's top-level keys. A scalar keeps its text; a block (list or map) keeps its lines."""
    keys, current = {}, None
    for line in front.splitlines():
        m = re.match(r"^([A-Za-z][\w-]*):(?: (.*))?$", line)
        if m:
            current = m.group(1)
            keys[current] = m.group(2) if m.group(2) is not None else []
        elif line.strip() and not line.lstrip().startswith("#"):
            keys[current].append(line)
    return keys


def yaml_text(value):
    """The text a one-line YAML scalar stands for, plain or in single quotes. Why it is so strict: a plain one that opens
    with `"`, as a hook command's quoted program does, is no YAML at all, and the engine would drop the frontmatter."""
    if value.startswith("'"):
        assert re.fullmatch(r"'(?:[^']|'')*'", value), "not one single-quoted scalar: " + value
        return value[1:-1].replace("''", "'")
    assert not re.match(r"[\"&*!|>%@`\[{#]", value) and ": " not in value and " #" not in value, "quote it: " + value
    return value


def hooks_of(front):
    """Each hook of an agent file's frontmatter as (event, matcher, command, the comment right above its matcher)."""
    found, event, matcher, why = [], None, None, None
    lines = front.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^  (\w+):$", line)
        if m:
            event = m.group(1)
        m = re.match(r"^    - matcher: (.+)$", line)
        if m:
            matcher, why = m.group(1), lines[i - 1].strip()
        m = re.match(r"^          command: (.+)$", line)
        if m:
            found.append((event, matcher, yaml_text(m.group(1)), why))
    return found


def frontmatter(text):
    """The top-level keys of the text's frontmatter, or None when it opens with none."""
    try:
        front, _ = front_and_body(text)
    except AssertionError:
        return None
    return top(front)


def section(text, heading):
    """The text under a `## <heading>` line, up to the next `## ` heading."""
    return text.split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]


def png_encode(width, height, depth, colour, raw, plte=b"", trns=None):
    """A PNG's bytes: its header, an optional palette and tRNS chunk, and raw (each scanline with its filter byte in
    front) compressed into one IDAT."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    header = struct.pack(">IIBBBBB", width, height, depth, colour, 0, 0, 0)
    return (PNG_SIGNATURE + chunk(b"IHDR", header) + (chunk(b"PLTE", plte) if plte else b"")
            + (chunk(b"tRNS", trns) if trns is not None else b"") + chunk(b"IDAT", zlib.compress(bytes(raw)))
            + chunk(b"IEND", b""))


def png_bytes(side, depth, colour, line, plte=b"", trns=None):
    """A square PNG whose every scanline is `line` (filter 0), with an optional palette and tRNS chunk."""
    return png_encode(side, side, depth, colour, (b"\x00" + line) * side, plte, trns)


def png_file(path, pixels, colour=2, filters=(0,)):
    """Write pixels, rows of (r, g, b), as an 8-bit PNG of colour type 2 (RGB) or 6 (RGBA, opaque), each scanline
    filtered by the next of filters (0 none, 1 sub, 2 up, 3 average, 4 Paeth), as a capture's PNG may be."""
    bpp = 3 if colour == 2 else 4
    raw, prev = bytearray(), bytes(len(pixels[0]) * bpp)
    for y, row in enumerate(pixels):
        line = bytes(v for p in row for v in (p if colour == 2 else (*p, 255)))
        kind = filters[y % len(filters)]
        out = bytearray([kind])
        for i, v in enumerate(line):
            a, b, c = line[i - bpp] if i >= bpp else 0, prev[i], prev[i - bpp] if i >= bpp else 0
            if kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                a = a if pa <= pb and pa <= pc else b if pb <= pc else c
            out.append((v - (0, a, b, (a + b) // 2, a)[kind]) & 255)
        raw += out
        prev = line
    with open(path, "wb") as f:
        f.write(png_encode(len(pixels[0]), len(pixels), 8, colour, raw))


def png_size(path):
    """A PNG's (width, height), from its header."""
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == PNG_SIGNATURE, path
    return struct.unpack(">II", head[16:24])


def read_png(path):
    """(width, height, rows of (r, g, b, a) pixels) of an 8-bit RGBA or RGB PNG, by the standard library alone."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:8] == PNG_SIGNATURE, path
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
