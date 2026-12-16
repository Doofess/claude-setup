"""The SessionStart hook capture.ps1 writes into a -Profile or -Font demo's settings: python -I -S profile_id.py <marker>.

It writes the Windows Terminal profile the demo's tab opened in, WT_PROFILE_ID as Terminal set it in the tab (the
value the better-tui mod reads), so capture.ps1 can tell a tab that missed its profile from what the mod draws. It
always exits 0, so the demo shows no hook error.
"""

import os
import sys


def main(argv):
    try:
        with open(argv[1], "w", encoding="utf-8") as f:
            f.write(os.environ.get("WT_PROFILE_ID", ""))
    except (OSError, IndexError):
        pass  # capture.ps1 then reads no profile, which fails its check
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
