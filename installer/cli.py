"""The command line, and the order of a run."""
import argparse
import importlib
import os
import pkgutil
import subprocess
import sys

from . import config, dropped, parts, report
from .checkout import ANY_CHECKOUT, Checkout
from .jsonfile import Unreadable
from .run import Run

UNDER_LOCK = "--under-lock"  # the first argument of the run the lock's command starts; the person never types it
LOCK_HELD = "LEAD_MACHINE_LOCK_HELD"  # machine_lock.py sets it for the command it runs under the lock


def find_parts():
    """Each part in parts/, in the order they run."""
    found = [importlib.import_module("%s.%s" % (parts.__name__, module.name)).PART
             for module in pkgutil.iter_modules(parts.__path__)]
    return sorted(found, key=lambda part: part.order)


def parse(argv, found):
    parser = argparse.ArgumentParser(
        prog="install.py", allow_abbrev=False,
        description="Puts claude-setup on this PC, then checks it. Safe to run again: a second run repairs the first.")
    parser.add_argument("--check", action="store_true", help="only print the table of what is right and wrong here; "
                        "changes nothing, and exits 1 when a row fails")
    parser.add_argument("--json", action="store_true", help="with --check, print the table as JSON alone")
    parser.add_argument(ANY_CHECKOUT, action="store_true", help="install the commit checked out here, from a "
                        "worktree or a branch other than main too")
    parser.add_argument("--replace-existing", action="store_true", help="replace files of yours that the setup has its "
                        "own of, each after a copy into ~/.claude/backups")
    options = config.options(found)
    for option in options:
        option.add_flags(parser)
    for part in found:
        part.add_flags(parser)
    args = parser.parse_args(argv)
    if args.json and not args.check:
        parser.error("--json goes with --check")
    chosen = [option.flag for option in options if getattr(args, option.key) is not None]
    if args.check and chosen:
        # Why: the check says how the PC stands to what it chose, and would neither keep nor test a new choice.
        parser.error("--check goes by what this PC has chosen, so leave out %s" % ", ".join(chosen))
    return args


def refusal(run, found, argv, ask):
    """Why this run must not go on, or "". Only reads, and asks for the choices not made yet, whose flags argv gets."""
    why = run.checkout.refusal()
    if why:
        return why
    try:
        run.read()  # before the questions: a run stopped by a file after them would lose what was typed
        for part in found:
            part.read(run)
        argv += config.settle(run, found, ask)
    except Unreadable as error:
        return "%s: this installer needs what it says, so put it right or move it away, then run this again" % error
    if run.unanswered:
        return config.unanswered(run, argv)
    theirs = run.persons(run.on(found))
    if run.args.replace_existing or not theirs:
        return ""
    return "\n".join([
        "these files on this PC are yours, and the setup would replace them, so nothing was written:",
        *("  " + run.show(path) for path in theirs),
        "To go on, with a copy of each in ~/.claude/backups first, run " + run.checkout.command(
            *argv, "--replace-existing")])


def again_under_lock(root, argv):
    """Run this installer again under the lead plugin's machine-wide lock, which a merge to main takes too; its exit
    code. Why a run of its own under the lock's command: when that ends, a crash included, the install ends with it
    (on Windows) and never goes on unlocked. A run already under the lock goes straight on."""
    lock = os.path.join(root, "plugins", "lead", "scripts", "machine_lock.py")
    return subprocess.run([sys.executable, "-I", "-S", lock, sys.executable, os.path.join(root, "install.py"),
                           UNDER_LOCK, *argv]).returncode


def install(run, found):
    for part in found:
        report.step(part.name)
        for path, data in run.files(part).items():
            with run.step(part, run.show(path)):
                run.write(path, data)
        with run.step(part):
            part.install(run)


def main(root, argv):
    """Refuse or go on, wait for the lock, then look again, as the PC may have changed meanwhile, and install."""
    report.start()
    under_lock = argv[:1] == [UNDER_LOCK]
    argv = argv[under_lock:]
    found = find_parts()
    args = parse(argv, found)
    run, fault = Run(Checkout(root, args.any_checkout), args), ""
    if args.check:
        try:
            config.settle(run, found, ask=False)
            found = run.on(found)
        except Unreadable as error:
            found, fault = [], str(error)
    else:
        # Why never under the lock, whoever took it: a merge or another install would wait for the person's answer.
        why = refusal(run, found, argv, ask=LOCK_HELD not in os.environ and sys.stdin.isatty() and sys.stdout.isatty())
        if not why and not under_lock:
            return again_under_lock(root, argv)
        if not why:
            found = run.on(found)
            before = run.state.values.get("files", {})
            why = run.record(found)
        if why:
            print("install.py: " + why, file=sys.stderr)
            return 1
        config.tell_carried(run)
        install(run, found)
        # Why last: a run that is cut off leaves too much on the PC, never too little, and the next one finishes it.
        dropped.remove(run, found, before)
    rows = [config.row(run, fault), *(row for part in found for row in run.rows(part)), *dropped.row(run, found)]
    return report.finish(rows, run.failures, "run " + run.checkout.command(), args.json)
