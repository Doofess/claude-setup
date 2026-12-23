"""Print the path of the user's taste notes on this PC. The file itself may not be there yet.

Usage: python notes.py
Exit 1 when this PC has none, the reason on stderr.
"""
import json
import os
import sys

# The designer:loop skill's scripts sit beside this skill's folder in the plugin: render.py knows the setup's config.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "loop", "scripts"))
from render import CONFIG, installer


def none(why):
    print("no taste notes on this PC: " + why, file=sys.stderr)
    sys.exit(1)


def chosen():
    """The config's synced folder."""
    try:
        with open(CONFIG, encoding="utf-8-sig") as f:
            config = json.load(f)
        if not isinstance(config, dict):
            raise ValueError("it holds no JSON object")
        if "syncedFolder" not in config:
            none("its synced folder is not chosen yet: %s asks for it" % installer())
        if config["syncedFolder"] is None:
            none("it has no synced folder, by the user's choice in %s" % CONFIG)
        synced = os.path.expanduser(config["syncedFolder"])
        if not os.path.isabs(synced):
            raise ValueError("syncedFolder is not a full path")
    except (OSError, ValueError, TypeError) as error:
        # Why no fallback to the old place: a PC with a config has moved, and notes put there would reach no other PC.
        none("%s cannot be used (%s)" % (CONFIG, error))
    return synced


def folder():
    """The folder the notes are in: under the config's synced folder, or, on a PC that has no config yet, where
    install.ps1 keeps them."""
    if os.path.exists(CONFIG):
        return os.path.join(chosen(), "designer")
    if not os.environ.get("OneDrive"):
        none("%s keeps them in OneDrive, which is not set up here" % installer())
    return os.path.join(os.environ["OneDrive"], "Claude", "designer")


def main():
    notes = folder()
    if not os.path.isdir(notes):
        none("%s is not there: %s makes it" % (notes, installer()))
    print(os.path.join(notes, "taste.md"))


if __name__ == "__main__":
    main()
