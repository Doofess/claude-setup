"""What each module in parts/ holds as PART: one thing the setup puts on a PC. Everything here but name and order is
optional. run is the Run of run.py; a message for the person is a report.line()."""


class Part:
    name = ""  # the heading of its step
    order = 0  # its place in a run, the lowest first
    old_installer = False  # True where install.ps1 wrote the same files, so on its PCs they are the setup's, not the person's

    @property
    def key(self):
        """Its name in the state file: its module's."""
        return type(self).__module__.rpartition(".")[2]

    def add_flags(self, parser):
        """Add its options to the argparse parser; run.args then has them. Leave the default None or False, so that a
        run without the option is told from one with it."""

    def files(self, run):
        """The whole files it owns, path on the PC to bytes. Only reads, as a check asks too. The run does the rest: it
        stops at one that is the person's, records them, backs up and writes each that is missing or differs. A file
        that holds something of the person's too (a settings file) is not one of these: change it in install()."""
        return {}

    def install(self, run):
        """What files() cannot say, after they are written: an installed program, a changed settings file (through
        run.write, which backs it up). What it raises is reported as this step's failure and the run goes on."""

    def rows(self, run):
        """Its report.Rows of the Same experience table, from what is on the PC. Only reads. What it raises becomes a
        failing row."""
        return []
