"""Where a plugin's marketplace comes from: the source a settings file's extraKnownMarketplaces gives for it, how `claude
plugin marketplace add` takes that, and whether the PC knows the marketplace from there. Why that is looked at: Claude
Code installs from whatever it knows by the name (2.1.357), which may be other code than the project asked for."""
import os
import re
from typing import NamedTuple

from . import jsonfile
from .memory import same

KNOWN = "plugins/known_marketplaces.json"  # in ~/.claude: Claude Code's record of the source each was added from
LOCAL = ("directory", "file")
# A repository on GitHub, by its name or any address: Claude Code takes each for the same one (2.1.332).
GITHUB = re.compile(r"(?:(?:https?|git|git\+https?|git\+ssh|ssh)://(?:[^@/?#]*@)?(?:www\.|ssh\.)?github\.com(?::\d+)?/"
                    r"|(?:[^/:@]+@)?(?:www\.|ssh\.)?github\.com:/?)?([\w-]+/[\w.-]+?)(?:\.git)?/?(?:[?#].*)?",
                    re.ASCII | re.IGNORECASE)
# The addresses after which the add reads a #ref; of any other it takes that for a part of the address (2.1.332).
GIT = re.compile(r"[\w.-]+@[^:/]+:.*|.*\.git|.*/_git/.*|https?://(www\.)?github\.com/.*")


class Source(NamedTuple):
    """Where a marketplace is, and what is pinned of it."""

    kind: str = ""  # Claude Code's word for it: github, git, url, directory and others
    at: str = ""  # the repository, URL or path; "" where the source says none, as nobody can add that one
    ref: str = ""
    path: str = ""  # the marketplace's own folder in the repository
    sparse: tuple = ()  # the folders of it to fetch

    def __str__(self):
        return re.sub("//[^@/]*@", "//", "%s %s" % self.place)  # not who signs in, as that may hold a password

    @property
    def place(self):
        """The kind and the place, the same for each way to say one."""
        found = self.kind in ("github", "git") and GITHUB.fullmatch(self.at)
        return ("github", found[1].lower()) if found else (self.kind, self.at)

    def is_at(self, other):
        mine, theirs = self.place, other.place
        return mine == theirs or self.kind in LOCAL and self.kind == other.kind and same(self.at, other.at)

    @property
    def pins(self):
        """Each pin as the person reads it."""
        pinned = (("ref", self.ref), ("path", self.path), ("sparsePaths", " ".join(sorted(self.sparse))))
        return ["%s %s" % pin for pin in pinned if pin[1]]

    @property
    def added(self):
        """What the add takes for it, and after --sparse."""
        ref = self.ref and (self.kind == "github" or GIT.fullmatch(self.at))
        return self.at + ("#" + self.ref if ref else ""), self.sparse if self.kind in ("github", "git") else ()

    @property
    def untold(self):
        """The pins the add has no way to take."""
        at, sparse = self.added
        told = Source(self.kind, self.at, self.ref if at != self.at else "", "", sparse)
        return [pin for pin in self.pins if pin not in told.pins]


# The one Claude Code knows of by itself, though a new PC may not have it yet.
OFFICIAL = {"claude-plugins-official": Source("github", "anthropics/claude-plugins-official")}


def declared(values, name, project):
    """The Source that a settings file with these values gives for the marketplace, or None. project is the folder a
    path in it counts from."""
    markets = values.get("extraKnownMarketplaces")
    source = parsed(markets.get(name) if isinstance(markets, dict) else None)
    if source and source.kind in LOCAL:
        # In full, as the add runs elsewhere.
        return source._replace(at=os.path.abspath(os.path.join(project, source.at)))
    return source


def parsed(entry):
    """The Source of an entry of extraKnownMarketplaces or of Claude Code's record; None for what is none."""
    held = entry.get("source") if isinstance(entry, dict) else None
    if not isinstance(held, dict):
        return None
    text = {key: value for key, value in held.items() if isinstance(value, str)}
    kind, at = text.get("source", ""), text.get("repo") or text.get("url") or text.get("path") or ""
    sparse = held.get("sparsePaths")
    return Source(kind, at, text.get("ref", ""), "" if kind in LOCAL else text.get("path", ""),
                  tuple(map(str, sparse)) if isinstance(sparse, list) else ())


def astray(run, name, wanted):
    """How the marketplace of that name, as the PC knows it, is not the wanted Source, and what puts that right, or
    None. Only reads."""
    try:
        known = parsed((jsonfile.read(run.claude / KNOWN) or {}).get(name))
    except jsonfile.Unreadable:
        known = None
    missing = [pin for pin in wanted.pins if not known or pin not in known.pins]
    if not known:
        said = "nothing in %s says that the %s marketplace is the project's %s" % (
            run.show(run.claude / KNOWN), name, " with ".join([str(wanted), *filter(None, [", ".join(missing)])]))
    else:
        parts = [] if known.is_at(wanted) else ["from %s, not the project's %s" % (known, wanted)]
        parts += ["without the project's " + ", ".join(missing)] if missing else []
        if not parts:
            return None
        said = "the %s marketplace is known here %s" % (name, " and ".join(parts))
    if wanted.untold:
        return said, ("`claude plugin marketplace add` takes no %s of a %s source, so take it out of extraKnownMarketplaces "
                      "in the project's settings" % (" and no ".join(wanted.untold), wanted.kind))
    at, sparse = wanted.added
    # Why not the add alone: it refuses a repository known by that name from elsewhere (2.1.357).
    return said, ("if the project's is the one you want, run `claude plugin marketplace remove %s`, which uninstalls every "
                  "plugin of it on this PC, then `claude plugin marketplace add %s --scope user`, then the installer" % (
                      name, " ".join(['"%s"' % at if " " in at else at, *(["--sparse", *sparse] if sparse else [])])))
