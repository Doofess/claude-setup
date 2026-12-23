"""The two JSON files the installer keeps in ~/.claude: what the person chose (config.py) and what the setup wrote
(state.py). Neither is guessed at: one that cannot be read stops the run, which names it."""
import json


class Unreadable(Exception):
    pass


def read(path):
    """The object the file holds, or None when there is no file."""
    try:
        values = json.loads(path.read_text("utf-8-sig"))
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError) as error:
        raise Unreadable("%s cannot be read (%s)" % (path, error)) from error
    if not isinstance(values, dict):
        raise Unreadable("%s holds no JSON object" % path)
    return values


def text(values):
    return json.dumps(values, indent=2, ensure_ascii=False) + "\n"
