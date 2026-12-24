"""The JSON files the installer reads and changes in the home: what the person chose (config.py), what the setup wrote
(state.py) and Claude Code's own. None is guessed at: one that cannot be read stops the run, or the step it is for, and is
named."""
import json


class Unreadable(Exception):
    pass


def read(path, blank=False):
    """The object the file holds, or None when there is no file; with blank, an empty one for a file of white space."""
    try:
        if path.is_dir():  # Windows says of a folder only that access is denied
            raise Unreadable("%s is a folder, not a file" % path)
        text = path.read_text("utf-8-sig")
        values = {} if blank and not text.strip(" \t\r\n") else json.loads(text, parse_constant=no_number)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError, RecursionError) as error:
        raise Unreadable("%s cannot be read (%s)" % (path, error)) from error
    if not isinstance(values, dict):
        raise Unreadable("%s holds no JSON object" % path)
    return values


def no_number(name):
    """NaN and its like, which Python alone takes: Claude Code reads nothing of a file with one."""
    raise ValueError("%s is no JSON" % name)


def text(values):
    # Why no NaN: 1e999, which JSON can hold, is one to Python by now, and Claude Code would lose the whole file to it.
    return json.dumps(values, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def data(values):
    """The file's bytes. Half a letter pair, which JSON can hold and UTF-8 cannot, stays the escape it was read from."""
    return text(values).encode("utf-8", "backslashreplace")
