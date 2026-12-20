"""Types into a live-check demo's console: python -I -S type_prompt.py <pid> <base64 text> types one prompt and presses
Enter; <pid> --keys <names> presses named keys; --check <names> only checks that each name is one of KEYS, and prints
them, lowercased, one a line.

capture.ps1 runs it for -Then and -Keys, and checks -Keys with --check before a window starts. Names are separated by
commas or spaces, in any case. It attaches to the console of the one process it names and writes key events into that
console's input buffer, so the demo reads them as typed keys. No window is focused and no other input is touched.
Exit 0 when typed, 2 when it cannot attach to that console, 3 when a write fails, 4 for a name that is no key (said on
stdout, before any attach). It prints nothing else: once detached from its own console, its handles may point nowhere,
so capture.ps1 reports from the exit code.
"""

import base64
import ctypes
import re
import sys
import time
import typing
from ctypes import wintypes

KEY_EVENT = 0x0001
VK_RETURN = 0x0D
LEFT_CTRL_PRESSED = 0x0008
GENERIC_READ_WRITE = 0x80000000 | 0x40000000
SHARE_READ_WRITE = 0x1 | 0x2
OPEN_EXISTING = 3
INVALID_HANDLE = ctypes.c_void_p(-1).value


class Key(typing.NamedTuple):
    """One key's record: its virtual key, scan code, char and control state."""
    vk: int
    scan: int
    char: str
    ctrl: int


# Each key -Keys takes. Why these alone (#444): ctrl+o opens the detailed transcript (this record, probed on 2.1.353),
# Escape closes a dialog or interrupts, Enter confirms one; a key that types text or cycles the permission mode
# (shift+tab) could send a prompt or widen the demo's mode, so none is listed.
KEYS = {
    "ctrl+o": Key(vk=0x4F, scan=0x18, char="\x0f", ctrl=LEFT_CTRL_PRESSED),
    "escape": Key(vk=0x1B, scan=0x01, char="\x1b", ctrl=0),
    "enter": Key(vk=VK_RETURN, scan=0, char="\r", ctrl=0),  # as -Then's own Enter
}


class KEY_EVENT_RECORD(ctypes.Structure):
    _fields_ = [("bKeyDown", wintypes.BOOL), ("wRepeatCount", wintypes.WORD), ("wVirtualKeyCode", wintypes.WORD),
                ("wVirtualScanCode", wintypes.WORD), ("UnicodeChar", wintypes.WCHAR), ("dwControlKeyState", wintypes.DWORD)]


class _EVENT(ctypes.Union):
    _fields_ = [("KeyEvent", KEY_EVENT_RECORD), ("_pad", ctypes.c_byte * 16)]


class INPUT_RECORD(ctypes.Structure):
    _fields_ = [("EventType", wintypes.WORD), ("Event", _EVENT)]


def records(text, vk=0, scan=0, ctrl=0):
    """Key down and key up for each UTF-16 unit of text."""
    units = text.encode("utf-16-le")
    out = []
    for i in range(0, len(units), 2):
        ch = units[i:i + 2].decode("utf-16-le", "surrogatepass")
        for down in (True, False):
            r = INPUT_RECORD(EventType=KEY_EVENT)
            r.Event.KeyEvent = KEY_EVENT_RECORD(bKeyDown=down, wRepeatCount=1, wVirtualKeyCode=vk,
                                                wVirtualScanCode=scan, UnicodeChar=ch, dwControlKeyState=ctrl)
            out.append(r)
    return out


def key_names(text):
    """The names in text, lowercased, or None after saying which is no key."""
    names = [n.lower() for n in re.split(r"[\s,]+", text) if n]
    unknown = [n for n in names if n not in KEYS]
    if names and not unknown:
        return names
    print("refused: -Keys takes %s, one or more, not '%s': a key outside them could type a prompt or change the "
          "demo's mode." % (", ".join(KEYS), unknown[0] if unknown else text))
    return None


def main(argv):
    if argv[1] == "--check":
        names = key_names(argv[2] if len(argv) > 2 else "")
        if not names:
            return 4
        print("\n".join(names))  # capture.ps1 reports and presses these, so it parses no name itself
        return 0
    pid = int(argv[1])
    if argv[2] == "--keys":
        names = key_names(argv[3] if len(argv) > 3 else "")
        if not names:
            return 4
        # Why 0.3 s apart: a lone Escape reads as one only when no key follows at once; ESC then CR is alt+enter.
        steps = [(records(k.char, vk=k.vk, scan=k.scan, ctrl=k.ctrl), 0.3) for k in (KEYS[n] for n in names)]
    else:
        text = base64.b64decode(argv[2]).decode("utf-8")
        # Why one key at a time, and Enter after a pause: a burst of keys can read as a paste, where Enter is a new line.
        steps = [(records(ch), 0.5 if i == len(text) - 1 else 0.02) for i, ch in enumerate(text)]
        steps.append((records("\r", VK_RETURN), 0))
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.FreeConsole()
    if not k32.AttachConsole(pid):
        return 2
    handle = k32.CreateFileW("CONIN$", GENERIC_READ_WRITE, SHARE_READ_WRITE, None, OPEN_EXISTING, 0, None)
    if handle in (None, INVALID_HANDLE):
        return 2

    def write(batch):
        arr = (INPUT_RECORD * len(batch))(*batch)
        written = wintypes.DWORD()
        return k32.WriteConsoleInputW(wintypes.HANDLE(handle), arr, len(batch), ctypes.byref(written))

    try:
        for batch, pause in steps:
            if not write(batch):
                return 3
            time.sleep(pause)
    finally:
        k32.CloseHandle(wintypes.HANDLE(handle))
        k32.FreeConsole()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
