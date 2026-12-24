"""The settings template: the repo's settings.json, merged into the person's ~/.claude/settings.json. The rules go by the
shape of what the template holds, so no list of keys stands beside the merge:

  an object      key by key, at any depth, so every key the template does not name stays the person's
  a list         the person's entries, then those of the template's it lacks
  anything else  the template's
  modelSettings  the one place where the person's value wins (#524, the owner): only what they left out, and what the
                 setup itself wrote there, is the template's
  skillOverrides one the template no longer has goes, while it still says what the setup wrote
"""
import json
import os
import re
import shutil

from .. import commands, jsonfile, on_path, report
from ..part import Part
from ..report import FAIL, KEPT, OK, Row

TEMPLATE = "settings.json"
# The newest thing the setup leans on: skill overrides that count key by key at both levels (#470). The switches for
# claude.ai's skills and plugins are older (2.1.275, #249).
FLOOR = 2, 1, 346
SETUP = "https://code.claude.com/docs/en/setup"
# What Claude Code puts over the settings file's model, or over that model's own settings.
OUTRANKS = ("ANTHROPIC_MODEL", "ANTHROPIC_DEFAULT_OPUS_MODEL", "CLAUDE_CODE_EFFORT_LEVEL",
            "CLAUDE_CODE_AUTO_COMPACT_WINDOW")


def merge(theirs, ours):
    """ours put into theirs, as the module says; changes neither."""
    if isinstance(theirs, dict) and isinstance(ours, dict):
        return {**theirs, **{key: merge(theirs[key], value) if key in theirs else value for key, value in ours.items()}}
    if isinstance(theirs, list) and isinstance(ours, list):
        return theirs + [item for item in ours if not any(same(item, held) for held in theirs)]
    return ours


def same(one, other):
    """Why by their JSON: to Python 0 is False and 1 is True, and Claude Code takes neither for a switch."""
    return json.dumps(one, sort_keys=True) == json.dumps(other, sort_keys=True)


def misspelt(held, template):
    """The person's keys that are one the merge goes into but for their case, each with the right one, or "". Why they
    matter: Claude Code never read what is under them, and beside the template's own key nobody would see that."""
    into = {name.lower(): name for name, value in template.items() if isinstance(value, dict)}
    return ", ".join("%s (write %s)" % (key, into[key.lower()]) for key in held if into.get(key.lower(), key) != key)


def table(values, *keys):
    """The object at the end of keys, or an empty one where there is none."""
    for key in keys:
        values = values.get(key) if isinstance(values, dict) else None
    return values if isinstance(values, dict) else {}


def counts(key, value):
    """False for a value of a model's entry that Claude Code drops without a word: null, and a window that is neither
    "auto" nor a whole number from 100000 to 2^53-1 (2.1.336), "400k" among them."""
    if key != "autoCompactWindow":
        return value is not None
    return value == "auto" or type(value) in (int, float) and 100000 <= value < 2 ** 53 and value == int(value)


def setups(template, held, wrote):
    """The template's model settings that are the setup's to write, by model: all but those the person set."""
    return {model: {key: value for key, value in ours.items()
                    if not counts(key, table(held, "modelSettings", model).get(key))
                    or any(same(held["modelSettings"][model][key], known)
                           for known in (value, table(wrote, "modelSettings", model).get(key)))}
            for model, ours in template["modelSettings"].items()}


def said(held, key):
    """The key and its value as a row says them."""
    if key not in held:
        return key + " not set"
    value = held[key]
    plain = key == "effortLevel" and isinstance(value, str)
    return "%s %s" % (key, value if plain else json.dumps(value, ensure_ascii=False))


def switches(template):
    """The template's switches that keep what a person has on claude.ai out of Claude Code."""
    return [key for key in template if key.startswith("syncClaudeAi")]


def drifted(template, held):
    return [key for key in switches(template) if key not in held or not same(held[key], template[key])]


def sync_row(template, held):
    """Why a row (#249): with a switch gone, the person's claude.ai skills and plugins load in every session, and nothing
    says where they came from."""
    off = drifted(template, held)
    return Row("claude.ai sync", ", ".join(said(template, key) for key in switches(template)),
               ", ".join(said(held, key) for key in off or switches(template)), FAIL if off else OK)


def version_row(run):
    """New enough, and from its own installer, which alone updates itself. A check may ask this of a Claude Code that
    never ran: unlike its other commands, --version writes nothing in the home (2.1.357)."""
    name, expected = "Claude Code version", ">= %s, native installer" % ".".join(map(str, FLOOR))
    native = "install Claude Code with its native installer, as %s says, then " % SETUP
    own = native + "open a new terminal"
    if not commands.find("claude"):
        return Row(name, expected, "claude not found on PATH", FAIL, native + "run " + run.checkout.command())
    try:
        found = re.search(rb"\d+\.\d+\.\d+", commands.output("claude", "--version", timeout=60))
    except commands.CommandFailed as failed:
        return Row(name, expected, "unknown: %s" % failed, FAIL, own)
    if not found:
        return Row(name, expected, "unknown", FAIL, own)
    have = found[0].decode()
    kept = run.home / ".local/share/claude/versions" / have
    if not kept.exists():
        return Row(name, expected, "%s, not from the native installer: no %s" % (have, run.show(kept)), FAIL, own)
    actual, status, repair = have + ", native", OK, ""
    if not shutil.which("claude"):
        # This run does without, but the person types claude in a terminal, and right after its installer none finds it.
        said, status, repair = on_path.unfound(run)
        actual += "; " + said
    if tuple(map(int, have.split("."))) < FLOOR:
        status, repair = FAIL, ", then ".join(filter(None, [repair, "run claude update, then restart Claude Code"]))
    return Row(name, expected, actual, status, repair)


def model_row(template, held):
    """Whether the template's settings for the model it selects are the ones that model runs with. The template names it
    by family, opus say, and only a session knows which Opus that is, so the row judges the entry of that name, which
    applies to them all, and names whatever stands above it for one of them."""
    name, family = "Model settings", template["model"]
    want, have = table(template, "modelSettings", family), table(held, "modelSettings", family)
    if not want:
        return Row(name, "settings for %s in the template" % family,
                   "the template selects %s and has no settings for it" % family, FAIL,
                   "update this clone with git pull, then run the installer again")
    missing = ["%s, dropped by Claude Code" % said(have, key) if key in have else said(have, key)
               for key in want if not counts(key, have.get(key))]
    actual = "%s: %s" % (family, ", ".join(missing or [said(have, key) for key in want]))
    if missing or "model" not in held:
        return Row(name, listed(family, want), actual if missing else "model not set, " + actual, FAIL)
    apart = ["%s has its own %s" % (other, said(entry, key))
             for other, entry in table(held, "modelSettings").items() if other != family and family in other.lower()
             for key in want if counts(key, table(held, "modelSettings", other).get(key))
             and not same(entry[key], want[key])]
    if apart:
        apart.append("which model %s is cannot be told from here" % family)
    if not same(held["model"], family):
        apart.append("this PC selects %s" % held["model"])
    apart += ["%s is set, so Claude Code may use something else" % variable
              for variable in OUTRANKS if value_of(variable, held)]
    own = apart or any(not same(have[key], want[key]) for key in want)
    return Row(name, listed(family, want), "; ".join([actual, *apart]) if apart else
               "%s, whichever model %s is" % (actual, family), KEPT if own else OK)


def listed(family, entry):
    return "%s: %s" % (family, ", ".join(said(entry, key) for key in entry))


def value_of(variable, held):
    """What Claude Code has for an environment variable: the settings file's, even an empty one, hides the shell's."""
    for name, value in table(held, "env").items():
        if os.path.normcase(name) == os.path.normcase(variable):  # Windows alone takes a variable's name in any case
            return value
    return os.environ.get(variable)


class Settings(Part):
    name = "Settings template"
    order = 50  # before the plugins' parts, as `claude plugin` keeps its switches in the same file

    def path(self, run):
        return run.claude / "settings.json"

    def template(self, run):
        try:
            return json.loads(run.checkout.files(TEMPLATE)[TEMPLATE])
        except (commands.CommandFailed, KeyError, ValueError) as error:
            raise jsonfile.Unreadable("%s in this clone's commit cannot be read (%s)" % (TEMPLATE, error)) from error

    def read(self, run):
        """What the person's file holds, where the template can be merged into it."""
        held = jsonfile.read(self.path(run), blank=True) or {}
        wrong = misspelt(held, self.template(run))
        if wrong:
            raise jsonfile.Unreadable("%s has keys in a case Claude Code does not read: %s" % (self.path(run), wrong))
        return held

    def install(self, run):
        path, template, held = self.path(run), self.template(run), self.read(run)
        wrote = run.noted(self) or run.state.values  # install.ps1 kept its skillOverrides at the state file's top level
        ours = setups(template, held, wrote)
        new = merge(held, {**template, "modelSettings": ours})
        for skill, value in table(wrote, "skillOverrides").items():
            if skill not in template["skillOverrides"] and same(new["skillOverrides"].get(skill), value):
                new["skillOverrides"].pop(skill, None)
        if drifted(template, held) or any((run.claude / folder / "synced").exists() for folder in ("skills", "plugins")):
            report.line("what Claude Code had synced from claude.ai goes to ~/.claude/skills/.trash and "
                        "~/.claude/plugins/.trash at its next start")
        if not same(new, held):  # else the person's own layout of the same settings would go
            run.write(path, jsonfile.data(new))
        # Why after the file, unlike other records: one ahead of a write that never came would make what the setup wrote
        # before look like the person's.
        run.note(self, modelSettings=ours, skillOverrides=template["skillOverrides"])

    def rows(self, run):
        path, template, held, repair = self.path(run), self.template(run), {}, ""
        try:
            read = jsonfile.read(path, blank=True)
            held = read or {}  # a misspelt key hides none of what the others say
            actual, status = ("missing", FAIL) if read is None else ("ok", OK)
            wrong = misspelt(held, template)
        except jsonfile.Unreadable as error:
            wrong = str(error)
        if wrong:
            actual, status = "unreadable: " + wrong, FAIL
            repair = "put %s right or move it away, then run %s" % (run.show(path), run.checkout.command())
        return [Row("Claude Code settings", "%s, a JSON object" % run.show(path), actual, status, repair),
                sync_row(template, held), version_row(run), model_row(template, held)]


PART = Settings()
