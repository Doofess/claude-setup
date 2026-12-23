"""What installer/parts/lead.py needs of a scratch PC (tests/installer_harness.py): on Windows a registry whose Path a new
terminal would get, elsewhere a login file that puts ~/.local/bin on PATH."""
import os

# The fakes of reg and powershell share the PC's two Path values, each a file: what reg prints of one, and the one line
# add_to_path.ps1 adds a folder to.
REG = """
import pathlib
path = pathlib.Path(%r, 'machine-path' if 'HKLM' in args[1] else 'user-path')
if not path.exists():
    sys.exit(1)
said = '\\r\\n%%s\\r\\n    Path    REG_EXPAND_SZ    %%s\\r\\n\\r\\n' %% (args[1], path.read_text('utf-8'))
sys.stdout.buffer.write(said.encode('utf-8'))
"""
ADD = """
import pathlib
path = pathlib.Path(%r, 'user-path')
path.write_text(';'.join([path.read_text('utf-8') if path.exists() else '', args[-1]]).strip(';'), 'utf-8')
"""
# Ubuntu's own ~/.profile, its last lines.
PROFILE = """
# set PATH so it includes user's private bin if it exists
if [ -d "$HOME/.local/bin" ] ; then
    PATH="$HOME/.local/bin:$PATH"
fi
"""


def prepare(pc):
    pc.choose(shellProfileLine=True)
    if os.name != "nt":
        pc.put(".profile", PROFILE)
        return
    (pc.folder / "machine-path").write_text(pc.env["PATH"], "utf-8")
    pc.answer("reg", ["query"], REG % str(pc.folder))
    pc.answer("powershell", ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                             str(pc.clone / "installer/add_to_path.ps1")], ADD % str(pc.folder))
