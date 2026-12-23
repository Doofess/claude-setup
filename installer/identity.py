"""The person's commit identity in a clone, as a row of the table: without one, an agent's first commit there fails with
"Author identity unknown". The installer never sets it (#512): the name and the address are the person's to say."""
from .commands import CommandFailed, output
from .report import FAIL, OK, Row

EXPECTED = "user.name and user.email set"


def row(name, folder):
    """The row of that name for the clone in folder, whose identity may be its own or the person's global one."""
    if not (folder / ".git").exists():
        return Row(name, EXPECTED, "no clone in %s" % folder, FAIL)
    try:
        said = {key: output("git", "-C", folder, "config", "--default", "", "--get", key).decode("utf-8", "replace")
                .strip() for key in ("user.name", "user.email")}
    except CommandFailed as failed:  # caught here, as one clone git cannot read must not hide the other's row
        return Row(name, EXPECTED, "unreadable: " + " ".join(str(failed).split()), FAIL)
    missing = [key for key, value in said.items() if not value]
    if not missing:
        return Row(name, EXPECTED, "%(user.name)s <%(user.email)s>" % said, OK)
    # Why --global: it mends every clone at once, so rows that fail alike have one repair, which the table prints once.
    repair = "run " + ", then ".join('git config --global %s "YOUR %s"' % (key, key.partition(".")[2].upper())
                                     for key in missing)
    return Row(name, EXPECTED, ", ".join("no " + key for key in missing), FAIL, repair)
