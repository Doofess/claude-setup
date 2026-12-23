"""What the designer's parts share: the person's choice to have it, and the folder its tools are in."""
import os
from pathlib import Path

from .options import YesNo

SUPPORTED = os.name == "nt"  # macOS and Linux get a spec of their own (#512)

OPTION = YesNo("designer", "Have the designer, a graphic-designer agent started with the designer command, and its tools",
               asked=lambda run: SUPPORTED)


def tools():
    """The folder of what the designer uses that has no place of its own. install.ps1 uses it too."""
    return Path(os.environ["LOCALAPPDATA"], "designer-tools")
