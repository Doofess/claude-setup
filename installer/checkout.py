"""The clone install.py runs from, and the files of the commit checked out in it."""
import io
import os
import re
import sys
import tarfile

from . import commands

ANY_CHECKOUT = "--any-checkout"

def quoted(word):
    return word if re.fullmatch(r"[\w./:=@+-]+", word) else '"%s"' % word


class Checkout:
    def __init__(self, root, any_checkout):
        self.root, self.any_checkout = root, any_checkout

    def command(self, *args, root=None):
        """What the person types to run this clone's installer, or the one in another root, with args. Every command of
        the installer's own that it prints comes from here. Why --any-checkout where this run was given it: off main,
        the command is refused without it. Why quotes around all but plain words: a backslash too is lost without them,
        in Git Bash."""
        if self.any_checkout and ANY_CHECKOUT not in args:
            args = (ANY_CHECKOUT, *args)
        return " ".join([self.python(), '"%s"' % os.path.join(root or self.root, "install.py"), *map(quoted, args)])

    def python(self):
        """What the person types for the Python this run has: its plain name, or its path where that name is another
        Python, which may be one too old to run this. With forward slashes, so that no quotes are needed for them:
        PowerShell runs no command that starts with one."""
        name = "python" if os.name == "nt" else "python3"
        found = commands.find(name)
        if found and os.path.samefile(found, sys.executable):
            return name
        return quoted(sys.executable.replace("\\", "/") if os.name == "nt" else sys.executable)

    def git(self, *args):
        # --no-optional-locks: a check writes nothing, git's own index refresh included
        return commands.output("git", "--no-optional-locks", "-C", self.root, *args)

    def refusal(self):
        """Why an install must not take its files from here, in one line, or "". Why it wants the main checkout on main
        (#470): anywhere else it would put rules and skills nobody reviewed on the PC."""
        if not commands.find("git"):
            return "git not found on PATH: install git, or open a new terminal if it is installed, then run this again"
        try:
            top, own, shared = self.git("rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir",
                                        "--git-common-dir").decode("utf-8", "replace").splitlines()
        except commands.CommandFailed as failed:
            return "%s is no git clone, so run install.py from one (%s)" % (self.root, str(failed).splitlines()[0])
        if not os.path.samefile(top, self.root):
            return "%s is no git clone, only a folder inside %s: run install.py from a clone" % (self.root, top)
        if self.any_checkout:
            return ""
        on = commands.run("git", "-C", self.root, "symbolic-ref", "-q", "--short", "HEAD")
        branch = on.stdout.decode("utf-8", "replace").strip()
        where = "on branch " + branch if branch else "on a detached HEAD"
        otherwise = "or add %s to install the commit checked out here" % ANY_CHECKOUT
        if not os.path.samefile(own, shared):
            main = os.path.normpath(os.path.dirname(shared))
            return "%s is a worktree %s, not the main checkout on main: run %s, %s" % (
                self.root, where, self.command(root=main), otherwise)
        if branch != "main":
            return "%s is %s, not main: run git switch main, then %s, %s" % (self.root, where, self.command(), otherwise)
        return ""

    def files(self, folder):
        """The files the checked-out commit has under folder, path relative to it to bytes; none when it has no such
        folder. Why the commit, not the working files: an edit nobody committed never reaches the PC. The bytes are
        those a checkout writes, line endings included, as git archive applies the same filters."""
        if not self.git("ls-tree", "--name-only", "HEAD", folder):
            return {}
        found = {}
        with tarfile.open(fileobj=io.BytesIO(self.git("archive", "--format=tar", "HEAD", folder))) as tar:
            for entry in tar:
                if entry.isfile():
                    found[entry.name.removeprefix(folder + "/")] = tar.extractfile(entry).read()
        return found
