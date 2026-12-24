"""~/.claude/claude-setup.json, the per-PC config: what the person chose for this PC, and nothing the installer did
(state.py has that). A key it lacks was never chosen; null, or false, is a no. A folder is its full path. Every key no
option names stays. Its keys, fixed by #523 for all who read it, each written once its part exists:

  projectsFolder  the folder the project clones are in
  wikiUrl         the wiki's repository
  wikiFolder      the folder its clone is in
  syncedFolder    the folder a sync service shares between the person's PCs, or null
  betterTui       true to have better-tui installed
  designer        true to have the designer
  projects        the project clones set up with --project, a list of folders

And one of #525's, on macOS alone:

  shellProfileLine  true to let the installer add the line to the shell's profile that puts ~/.local/bin on PATH
"""
import contextlib
import os

from . import jsonfile, report
from .options import Folder

UNSET = object()
ROW = "Per-PC config"
CARRIED = "Your choices, as this PC had them before"

# Each PC has one, whatever its parts, so this option is here and not a part's.
PROJECTS_FOLDER = Folder("projectsFolder", "The folder your projects' clones are in",
                         offer=lambda run: "C:\\dev" if os.name == "nt" else str(run.home / "dev"))


class Config:
    def __init__(self, path):
        self.path = path
        self.values = jsonfile.read(path) or {}

    def held(self, option):
        """The option's value, or UNSET."""
        if option.key not in self.values:
            return UNSET
        try:
            return option.stored(self.values[option.key])
        except ValueError as error:
            raise jsonfile.Unreadable("%s cannot be used (%s: %s)" % (self.path, option.key, error)) from error


def needed(part):
    """The options a part cannot go without an answer to."""
    return [PROJECTS_FOLDER, *part.options]


def options(parts):
    """The options of all the parts, each once, in the order they are asked."""
    return list(dict.fromkeys([PROJECTS_FOLDER, *(option for part in parts for option in part.options)]))


def settle(run, parts, ask):
    """Give run.choices a value for each option: what a flag says, else what the config holds, else, with ask, what the
    person types, else what the PC chose earlier, and run.carried then names it. run.unanswered gets those with none.
    Returns the flags that say what was typed, for the run under the lock, which gets nothing else from this one, and
    for the command a stop names."""
    typed, before = [], {} if run.args.check else earlier(run, parts)
    for option in options(parts):
        given, held = getattr(run.args, option.key), run.config.held(option)
        offer = None
        if given is not None:
            run.answers[option.key] = option.merge(before.get(option.key) if held is UNSET else held, given)
        elif held is not UNSET:
            run.answers[option.key] = held
        else:
            asked = option.question and option.asked(run)
            if option.key in before and not (ask and asked):
                run.answers[option.key] = before[option.key]
                run.carried.append(option)
            elif asked:
                offer = before[option.key] if option.key in before else option.offer(run)
                if ask:
                    if not typed:
                        report.step("Your choices for this PC, asked once")
                    said = ask_person(option, offer)
                    ask = said is not UNSET
                if ask:
                    run.answers[option.key] = said
                    typed += option.flags(said)
                else:
                    run.unanswered[option] = offer
        # An unanswered one's offer: only a later question's offer reads it, as the parts that need it do not run.
        run.choices[option.key] = run.answers.get(option.key, offer)
    return typed


def earlier(run, parts):
    """What the parts say this PC chose before it had the config, by key; what an option would not take is no answer."""
    said, taken = {}, {}
    for part in parts:
        said.update(part.earlier(run))
    for option in options(parts):
        with contextlib.suppress(KeyError, ValueError):
            taken[option.key] = option.stored(said[option.key])
    return taken


def tell_carried(run):
    """Name each choice that was taken from what the PC chose earlier, with nobody asked."""
    if run.carried:
        report.step(CARRIED)
        width = max(len(option.key) for option in run.carried)
        for option in run.carried:
            report.line("%s  %s" % (option.key.ljust(width), in_words(run.answers[option.key])))


def in_words(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    return (", ".join(value) if isinstance(value, list) else value) or "none"


def ask_person(option, offer):
    """The person's answer at the terminal, asked for again until it is one; UNSET when nobody is there after all, as
    Windows says of NUL that it is a terminal, or when they stop here (Ctrl+C)."""
    while True:
        # Why not input()'s own prompt: on a terminal it goes to stderr, which a person may have sent elsewhere.
        print("    %s%s: " % (option.question, option.hint(offer)), end="", flush=True)
        try:
            return option.answer(input().strip(), offer)
        except ValueError as error:
            report.line("not taken: %s" % error)
        except (EOFError, KeyboardInterrupt):
            print()
            return UNSET


def row(run, fault):
    """The table's first row, the config's own; fault is why it could not be read, or "". The rows of a part that waits
    for a choice are left out, so this one speaks for them."""
    where, repair = run.show(run.config_path), ""
    if fault:
        actual, repair = "unreadable: " + fault, "put %s right, or move it away and run the installer again" % where
    elif not run.config.values:
        actual = "this PC is not set up yet"
    elif run.unanswered:
        actual = "not chosen yet: " + ", ".join(option.forms for option in run.unanswered)
    else:
        return report.Row(ROW, where, "each choice made", report.OK)
    return report.Row(ROW, where, actual, report.FAIL, repair)


def unanswered(run, argv):
    """What a run says that lacks a choice and cannot ask for it."""
    forms = {option.forms: option.question + (" (offer: %s)" % offer if offer else "")
             for option, offer in run.unanswered.items()}
    width = max(map(len, forms))
    return "\n".join([
        "these choices are not made yet, and nobody could be asked for them in this run, so nothing was written:",
        *("  %s  %s" % (form.ljust(width), question) for form, question in forms.items()),
        "Ask the person whose PC this is, then add each to: " + run.checkout.command(*argv)])
