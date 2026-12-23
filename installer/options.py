"""What the person chooses about their PC. One Option is one choice, whole: its key in the config, its question, its
flag and the flag that turns it off. A part brings its own by listing them in its options; one that two parts need is
made once in a module of installer/, and both list it."""
import argparse
import json
import os
import re
from pathlib import Path

OFF = object()  # what a --no- flag leaves in the arguments, where None says that no flag was given


class Option:
    """A line of text, as a wiki's URL is one.

    key       its name in the config and in run.choices; the flag is made of it, --wiki-url of wikiUrl
    question  one line, put at the terminal and shown where the option is missing and in --help. Without one it is never
              asked for nor missing, and run.choices has None until a flag gives it.
    offer     given the Run, whose choices hold the answers so far, what Enter takes; None: the person must say
    optional  True where the person may do without it: --no-wiki-url and the answer "none" make it null, which is a
              choice, as a key the config lacks is none yet
    asked     given the Run, False where this PC has no use for the question; the flag works there all the same
    """

    takes = "TEXT"

    def __init__(self, key, question="", offer=None, optional=False, asked=None):
        self.key, self.question, self.optional = key, question, optional
        self.offer = offer or (lambda run: None)
        self.asked = asked or (lambda run: True)
        name = re.sub("[A-Z]", lambda letter: "-" + letter[0].lower(), key)
        self.flag, self.no_flag = "--" + name, "--no-" + name

    @property
    def forms(self):
        """Its flags, as a person is told them."""
        return "%s %s" % (self.flag, self.takes) + (" or " + self.no_flag if self.optional else "")

    # ---- Its flags ----
    def add_flags(self, parser):
        """Add them, each with the key as its dest and no default, by which the rest tells that none was given."""
        parser.add_argument(self.flag, dest=self.key, metavar=self.takes, type=self._flag_value, help=self.question)
        if self.optional:
            parser.add_argument(self.no_flag, dest=self.key, action="store_const", const=OFF,
                                help="do without it: removes nothing")

    def _flag_value(self, text):
        try:
            return self.read(text)
        except ValueError as error:
            raise argparse.ArgumentTypeError(str(error)) from error  # argparse shows the words of no other

    def merge(self, held, given):
        """The value once a flag gave `given`, where the config held `held` (None where it held none)."""
        return None if given is OFF else given

    def flags(self, value):
        """The flags that give value."""
        return [self.no_flag] if value is None else [self.flag, value]

    # ---- Its values: read() and stored() raise ValueError, with the reason, for one it cannot take ----
    def read(self, text):
        """The value a flag's or an answer's text stands for."""
        if not text.strip():
            raise ValueError("it is empty")
        return text.strip()

    def stored(self, value):
        """The value a file holds as JSON: the config, which a person may have edited."""
        if value is None and self.optional:
            return None
        if not isinstance(value, str):
            raise ValueError("%r is no text" % (value,))
        return self.read(value)

    # ---- Its question ----
    def hint(self, offer):
        if offer is None:
            return " (Enter for none)" if self.optional else ""
        return " [%s%s]" % (offer, ", or none" if self.optional else "")

    def answer(self, text, offer):
        """The value the person's line stands for."""
        if self.optional and (text == "none" or not text and offer is None):
            return None
        if not text and offer is not None:
            return offer
        return self.read(text)


class Folder(Option):
    """A folder, by its full path, which the config holds as text. It need not be there yet."""

    takes = "FOLDER"

    def read(self, text):
        path = os.path.expanduser(super().read(text))
        # Why pathlib's word for it: os.path takes \dev, which hangs on the drive one is on. And C:dev, which Git Bash
        # makes of an unquoted C:\dev, is no full path either.
        if not Path(path).is_absolute():
            # As JSON has it, on one line: "C:\new" in a config typed by hand holds a line break.
            raise ValueError("%s is not a full path" % json.dumps(text.strip(), ensure_ascii=False))
        return os.path.normpath(path)


class YesNo(Option):
    """A yes or no, true or false in the config. It cannot offer a yes: what a person agrees to, they say themselves
    (#512, "Consent never defaults to yes")."""

    def __init__(self, key, question="", asked=None):
        super().__init__(key, question, asked=asked)

    @property
    def forms(self):
        return "%s or %s" % (self.flag, self.no_flag)

    def add_flags(self, parser):
        parser.add_argument(self.flag, dest=self.key, action="store_const", const=True, help=self.question)
        parser.add_argument(self.no_flag, dest=self.key, action="store_const", const=False,
                            help="do without it: removes nothing")

    def flags(self, value):
        return [self.flag if value else self.no_flag]

    def stored(self, value):
        if not isinstance(value, bool):
            raise ValueError("%r is neither true nor false" % (value,))
        return value

    def hint(self, offer):
        return " [Y/n]" if offer else " [y/N]"

    def answer(self, text, offer):
        if not text:
            return bool(offer)
        if text.lower() not in ("y", "yes", "n", "no"):
            raise ValueError("answer y or n")
        return text.lower() in ("y", "yes")
