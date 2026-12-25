"""What each module in parts/ holds as PART: one thing the setup puts on a PC. Everything here but name and order is
optional. run is the Run of run.py; a message for the person is a report.line()."""


class Part:
    name = ""  # the heading of its step
    order = 0  # its place in a run, the lowest first
    old_installer = False  # True where install.ps1 wrote the same files, so on its PCs they are the setup's, not the person's
    options = ()  # the person's choices it needs, each an Option of options.py: asked once, then in run.choices by key

    @property
    def key(self):
        """Its name in the state file: its module's."""
        return type(self).__module__.rpartition(".")[2]

    def on(self, run):
        """False where run.choices, or the system, leave the part out: no step, no files and no rows, and what it put on
        the PC before stays there. It is not asked while one of its options has no answer. Only reads."""
        return True

    def earlier(self, run):
        """What this PC chose before it had the config, by config key, whichever part's option that is. For a choice the
        config lacks it is the answer where nobody can be asked, and what Enter takes at the question. Only reads."""
        return {}

    def add_flags(self, parser):
        """Add to the argparse parser what a single run is told, which nothing remembers; run.args then has it. A choice
        that stays is one of options, not a flag of this kind."""

    def read(self, run):
        """Read the files of the person's that install() changes, and let the jsonfile.Unreadable out of one it could
        spoil: the run then stops with it, before it asks or writes anything. Asked of every part, with run.choices
        still empty. A fault that need not cost the rest is install()'s to raise."""

    def files(self, run):
        """The whole files it owns, path on the PC to bytes. Only reads, as a check asks too. The run does the rest: it
        stops at one that is the person's, records them, backs up and writes each that is missing or differs, and with
        roots() removes those it has no more. A file that holds something of the person's too (a settings file) is not one
        of these: change it in install()."""
        return {}

    def roots(self, run):
        """The folders files() puts its files in, for a part whose files come from the commit alone. Naming them has the
        run remove each file it recorded for the part that files() has no more, and each folder that leaves empty, but
        never these. Why a part opts in: one that forgets to leaves litter, where one that forgot to opt out would lose
        the person's own data, as files() may also leave a file out for a choice of theirs or a folder that is away."""
        return ()

    def install(self, run):
        """What files() cannot say, after they are written: an installed program, a changed settings file (through
        run.write, which backs it up). What it raises is reported as this step's failure and the run goes on."""

    def rows(self, run):
        """Its report.Rows of the Same experience table, from what is on the PC. Only reads. What it raises becomes a
        failing row."""
        return []
