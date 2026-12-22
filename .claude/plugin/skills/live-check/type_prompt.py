"""Types one prompt into a live-check demo's console: python -I -S type_prompt.py <pid> <base64 text> types the text and
presses Enter.

capture.ps1 runs it for -Then. It attaches to the console of the one process it names and writes key events into that
console's input buffer, so the demo reads them as typed keys. No window is focused and no other input is touched.
Exit 0 when typed, 2 when it cannot attach to that console, 3 when a write fails. It prints nothing: once detached from
its own console, its handles may point nowhere, so capture.ps1 reports from the exit code.
"""

import base64
import ctypes
import sys
import time
from ctypes import wintypes

KEY_EVENT = 0x0001
VK_RETURN = 0x0D
GENERIC_READ_WRITE = 0x80000000 | 0x40000000
SHARE_READ_WRITE = 0x1 | 0x2
OPEN_EXISTING = 3
INVALID_HANDLE = ctypes.c_void_p(-1).value


class KEY_EVENT_RECORD(ctypes.Structure):
    _fields_ = [("bKeyDown", wintypes.BOOL), ("wRepeatCount", wintypes.WORD), ("wVirtualKeyCode", wintypes.WORD),
                ("wVirtualScanCode", wintypes.WORD), ("UnicodeChar", wintypes.WCHAR), ("dwControlKeyState", wintypes.DWORD)]


class _EVENT(ctypes.Union):
    _fields_ = [("KeyEvent", KEY_EVENT_RECORD), ("_pad", ctypes.c_byte * 16)]


class INPUT_RECORD(ctypes.Structure):
    _fields_ = [("EventType", wintypes.WORD), ("Event", _EVENT)]


def records(text, vk=0):
    """Key down and key up for each UTF-16 unit of text."""
    units = text.encode("utf-16-le")
    out = []
    for i in range(0, len(units), 2):
        ch = units[i:i + 2].decode("utf-16-le", "surrogatepass")
        for down in (True, False):
            r = INPUT_RECORD(EventType=KEY_EVENT)
            r.Event.KeyEvent = KEY_EVENT_RECORD(bKeyDown=down, wRepeatCount=1, wVirtualKeyCode=vk,
                                                wVirtualScanCode=0, UnicodeChar=ch, dwControlKeyState=0)
            out.append(r)
    return out


def main(argv):
    pid = int(argv[1])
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
