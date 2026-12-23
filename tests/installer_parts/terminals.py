"""What installer/parts/terminals.py needs of a scratch PC (tests/installer_harness.py): on Windows a registry of its own,
PowerShell 7, and Windows Terminal and VS Code as each is before its person changes much. Elsewhere it needs nothing."""
import json
import os

PERSONAL = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
USERS_POLICY = r"HKCU\Software\Microsoft\PowerShell\1\ShellIds\Microsoft.PowerShell"
PINS = {"MachinePolicy": r"HKLM\Software\Policies\Microsoft\Windows\PowerShell",
        "UserPolicy": r"HKCU\Software\Policies\Microsoft\Windows\PowerShell"}

# The fake reg keeps its keys in one JSON file: a key to its values, each a type and what reg prints of it.
QUERY = """
import pathlib
kind, value = json.loads(pathlib.Path(%r).read_text('utf-8')).get(args[1], {}).get(args[3], (None, None))
if kind is None:
    sys.exit('ERROR: The system was unable to find the specified registry key or value.')
said = '\\r\\n%%s\\r\\n    %%s    %%s    %%s\\r\\n\\r\\n' %% (args[1], args[3], kind, value)
sys.stdout.buffer.write(said.encode('utf-8'))
"""
ADD = """
import pathlib
file = pathlib.Path(%r)
keys = json.loads(file.read_text('utf-8'))
keys.setdefault(args[1], {})[args[args.index('/v') + 1]] = [args[args.index('/t') + 1], args[args.index('/d') + 1]]
file.write_text(json.dumps(keys), 'utf-8')
"""

TERMINAL = "AppData/Local/Packages/Microsoft.WindowsTerminal_8wekyb3d8bbwe/LocalState/settings.json"
TERMINAL_SETTINGS = """// Windows Terminal's own, as its first start writes them
{
    "defaultProfile": "{61c54bbd-c2c6-5271-96e7-009a87ff44bf}",
    "profiles": {
        "defaults": {},
        "list": [
            {
                "guid": "{61c54bbd-c2c6-5271-96e7-009a87ff44bf}",
                "name": "Windows PowerShell"
            },
            {
                "guid": "{574e775e-4f2a-5b96-ac1e-a2962a402336}",
                "name": "PowerShell",
                "source": "Windows.Terminal.PowershellCore"
            }
        ]
    }
}
"""
CODE = "AppData/Local/Programs/Microsoft VS Code/Code.exe"
CODE_SETTINGS = "AppData/Roaming/Code/User/settings.json"


def registry(pc):
    """The file of the scratch PC's registry."""
    return pc.folder / "registry.json"


def set_value(pc, key, name, value, kind="REG_SZ"):
    """Have the registry hold the value under the key; None takes it away."""
    keys = json.loads(registry(pc).read_text("utf-8"))
    keys.setdefault(key, {}).pop(name, None)
    if value is not None:
        keys[key][name] = [kind, value]
    registry(pc).write_text(json.dumps(keys), "utf-8")


def value(pc, key, name):
    """What the registry holds there, or None."""
    return json.loads(registry(pc).read_text("utf-8")).get(key, {}).get(name, (None, None))[1]


def prepare(pc):
    if os.name != "nt":
        return
    registry(pc).write_text("{}", "utf-8")
    set_value(pc, PERSONAL, "Personal", r"%USERPROFILE%\Documents", "REG_EXPAND_SZ")
    for key in (PERSONAL, USERS_POLICY, *PINS.values()):
        pc.answer("reg", ["query", key], QUERY % str(registry(pc)))
    pc.answer("reg", ["add", USERS_POLICY], ADD % str(registry(pc)))
    pc.answer("pwsh", ["--version"], "print('1.0')")  # as tools.py has it
    pc.put(TERMINAL, TERMINAL_SETTINGS)
    pc.put(CODE, "")
