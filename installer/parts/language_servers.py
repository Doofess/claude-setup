"""Claude Code's recommendation of language-server plugins, off on the whole PC (#494): it once installed one at user
scope by itself, and a project that wants one turns its plugin on in its own settings. The switch is a key of
~/.claude.json, Claude Code's own file, which every running session writes."""
import contextlib
import time

from .. import jsonfile, report
from ..part import Part
from ..report import FAIL, OK, Row

KEY = "lspRecommendationDisabled"
TRIES, PAUSE, STALE = 50, 0.1, 10


class Locked(Exception):
    pass


@contextlib.contextmanager
def claude_codes_lock(path):
    """Hold the lock Claude Code saves the file under, a folder beside it that is stale after 10 seconds. Without it a
    session could save between this run's read and its write, and one of the two would be lost."""
    lock = path.with_name(path.name + ".lock")
    for _ in range(TRIES):
        try:
            lock.mkdir()
            break
        except (FileExistsError, PermissionError):  # Windows says the second of a folder that is just going
            with contextlib.suppress(OSError):  # gone or taken meanwhile: the next try sees which
                if time.time() - lock.stat().st_mtime > STALE:
                    lock.rmdir()
        time.sleep(PAUSE)
    else:
        raise Locked("~/%s stays locked by a session of Claude Code, so the file is left as it is: run this again" %
                     lock.name)
    taken = lock.stat().st_mtime_ns
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            if lock.stat().st_mtime_ns == taken:  # else a session took it over as stale, and it is theirs
                lock.rmdir()


class LanguageServers(Part):
    name = "Language-server recommendation"
    order = 80  # after the plugins' parts, as ~/.claude.json may first come from their `claude plugin`

    def path(self, run):
        return run.home / ".claude.json"

    def install(self, run):
        path = self.path(run)
        held = jsonfile.read(path)
        if held is None:
            report.line("no %s yet: Claude Code makes it the first time it starts" % run.show(path))
        elif held.get(KEY) is not True:
            with claude_codes_lock(path):
                run.write(path, jsonfile.data({**jsonfile.read(path), KEY: True}))

    def rows(self, run):
        path, repair = self.path(run), ""
        try:
            held = jsonfile.read(path)
        except jsonfile.Unreadable as error:
            held, actual = {}, "unreadable: %s" % error
            repair = "put %s right, then run %s" % (run.show(path), run.checkout.command())
        else:
            if held is None:
                held, actual = {}, "no %s" % run.show(path)
                repair = "start claude once, then run %s" % run.checkout.command()
            else:
                actual = "%s %s" % (KEY, str(held[KEY]).lower() if KEY in held else "not set")
        return [Row("LSP recommendation", "%s true in %s" % (KEY, run.show(path)), actual,
                    OK if held.get(KEY) is True else FAIL, repair)]


PART = LanguageServers()
