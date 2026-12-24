"""SETUP.md, the guide an agent sets a PC up by (#540, spec #512), held against the installer itself: what it names is what
install.py says and does on the scratch PC, tests/installer_harness.py's, with every part. And the pages a person reads,
README.md, docs/manual.md and terminal/README.md (#542): their links lead somewhere, and the commands they copy are of
options, flags, files and skills that are there."""
import os
import re
import subprocess
import sys
import unittest
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from installer_harness import EVERY_PART, ROOT, InstallerTest

# The other programs whose commands the guide gives: an option after one of these is that program's own.
OTHERS = ("brew", "claude", "curl", "gh", "git", "irm", "node", "python --version", "python3 --version", "sudo", "winget")
# A whole one: `--no-` alone, which the guide says of those that start so, is none.
OPTION = r"(?<![\w-])--[a-z]+(?:-[a-z]+)*(?![\w-])"
DOCS = ("README.md", "docs/manual.md", "terminal/README.md", "SETUP.md")
FENCE = r"(?ms)^ *```[^\n]*\n(.*?)^ *``` *$"
PLUGINS = {"setup": ".claude/plugin", "designer": "plugins/designer", "lead": "plugins/lead"}


def read(doc):
    return (ROOT / doc).read_text("utf-8")


def spans(text):
    """What the page gives to be copied: each line of its code blocks, and each code span of its prose, on one line."""
    lines = [line.strip() for block in re.findall(FENCE, text) for line in block.splitlines()]
    return lines + [" ".join(span.split()) for span in re.findall(r"`([^`]+)`", re.sub(FENCE, "", text))]


def anchors(text):
    """The anchor of each heading, as GitHub makes it; a `#` in a code block is a comment, not a heading."""
    found = []
    for heading in re.findall(r"(?m)^#+ +(.*?)\s*$", re.sub(FENCE, "", text)):
        slug = re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
        found.append(slug if slug not in found else "%s-%d" % (slug, sum(one.startswith(slug) for one in found)))
    return found


def broken_links(doc, text):
    """Each link of the page at doc, a path in the repository, to a file or a heading that is not there."""
    prose = re.sub(r"`[^`]*`", "code", re.sub(FENCE, "", text))
    broken = []
    for link in re.findall(r"\]\(([^)\s]+)\)", prose):
        if re.match(r"[a-z]+:", link):
            continue
        path, _, anchor = unquote(link).partition("#")
        target = (ROOT / doc).parent / path if path else ROOT / doc
        if not target.exists() or (
                anchor and anchor not in anchors(text if not path else target.read_text("utf-8"))):
            broken.append(link)
    return broken


def broken_commands(text, options, flags, files):
    """Each thing a copied command names that is not there: an option of install.py's, a flag of install.ps1's, a script
    or a test of this repository, or a skill of one of its plugins."""
    broken = []
    for span in spans(text):
        if "install.py" in span:
            broken += [word for word in re.findall(OPTION, span.split("install.py", 1)[1]) if word not in options]
        # install.ps1's flags, after its name or alone, as a table of them writes one.
        after = span.split("install.ps1", 1)[1] if "install.ps1" in span else span
        if "install.ps1" in span or re.match(r"-[A-Z]\w+(?: <[^>]*>)?$", span):
            broken += [word for word in re.findall(r"(?<![\w-])-[A-Z]\w+", after) if word[1:] not in flags]
        if re.match(r"(?:python3?|pwsh|git|& |\"\$\()", span):
            for script in re.findall(r"[\w.$~/\\:-]*[\w-]\.(?:py|ps1)\b", span):
                # By its last folder and name: an installed copy's path names the folder of the repository it is from.
                end = "/".join(script.replace("\\", "/").split("/")[-2:])
                end = end.split("/")[-1] if end.split("/")[0] in (".", "claude-setup") else end
                if not any(file == end or file.endswith("/" + end) for file in files):
                    broken.append(script)
        for module, name in re.findall(r"\btests\.(test_\w+)(?:\.(\w+))?", span):
            path = ROOT / "tests" / (module + ".py")
            if not path.is_file() or name and not re.search(r"(?m)^class %s\b" % name, path.read_text("utf-8")):
                broken.append("tests.%s %s" % (module, name))
        skill = re.match(r"/?(%s):([\w-]+)" % "|".join(PLUGINS), span)
        if skill:
            plugin, name = ROOT / PLUGINS[skill[1]], skill[2]
            if not (plugin / "skills" / name / "SKILL.md").is_file() and not (plugin / "agents" / (name + ".md")).is_file():
                broken.append(span)
    return broken


def guide():
    return (ROOT / "SETUP.md").read_text("utf-8")


def options_named():
    """Each option the guide gives as the installer's: any in its prose and code, but for other programs' commands."""
    commands = r"(?m)(?<=`)(?:%s)\b[^`\n]*(?=`)|^ *(?:%s)\b.*$" % (("|".join(map(re.escape, OTHERS)),) * 2)
    return set(re.findall(OPTION, re.sub(commands, "", guide())))


def files_named():
    """Each file the guide names: one of the PC's, from ~/, or of this repository, by its ending or a slash after its folder."""
    text = re.sub(r"https?://[^\s`)]+|`~/dev`", "", guide())  # ~/dev is what the installer offers, tested as that
    return set(re.findall(r"(?<![\w./\\-])(?:~/[\w./-]*\w|[\w.-]+/[\w./-]*\w|[\w.-]+\.(?:py|ps1|md|json|toml))", text))


class SetupGuideTest(InstallerTest):
    PARTS = EVERY_PART

    def test_each_option_it_names_is_one_the_installer_has(self):
        said = self.pc.install("--help").out
        there = set(re.findall(r"(?m)^  (?:-h, )?(--[a-z-]+)", said))
        self.assertIn("--check", there, said)
        self.assertIn("--check", options_named())
        self.assertEqual(options_named() - there, set())

    def test_it_has_each_choice_a_new_pc_is_asked_for(self):
        self.pc.never_chose()
        said = self.pc.install().err
        asked = {option for line in re.findall(r"(?m)^  --.*?  ", said) for option in re.findall(OPTION, line)}
        self.assertIn("--projects-folder", asked, said)
        self.assertEqual(asked - options_named(), set())
        # The one offer the person hears before there is a clone to run the installer from.
        offered = re.search(r"--projects-folder .*\(offer: (.*)\)", said)[1].replace(str(self.pc.home) + os.sep, "~/")
        self.assertIn("`%s`" % offered, guide())

    def test_a_run_needs_no_terminal_that_finds_claude(self):
        # So the guide has nobody open a new terminal, or log in again, for Claude Code before the first run (#524).
        self.pc.off_path("claude")
        ran = self.pc.install()
        self.assertEqual(ran.code, 0, ran)
        self.assertIn("plugin", {args[0] for args in self.pc.calls("claude")})


class PublicDocsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        said = subprocess.run([sys.executable, str(ROOT / "install.py"), "--help"], capture_output=True, text=True,
                              check=True).stdout
        cls.options = set(re.findall(r"(?m)^  (?:-h, )?(--[a-z-]+)", said))
        param = re.search(r"(?m)^param\((.*)\)\s*$", read("install.ps1"))[1]
        cls.flags = set(re.findall(r"\$(\w+)", param))
        cls.files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True,
                                   check=True).stdout.split()

    def test_each_link_leads_to_a_file_and_a_heading_that_are_there(self):
        for doc in DOCS:
            with self.subTest(doc=doc):
                self.assertEqual(broken_links(doc, read(doc)), [])

    def test_each_copied_command_names_what_is_there(self):
        self.assertLessEqual({"--check", "--project"}, self.options)
        self.assertLessEqual({"Check", "Project"}, self.flags)
        for doc in DOCS:
            with self.subTest(doc=doc):
                self.assertEqual(broken_commands(read(doc), self.options, self.flags, self.files), [])

    def test_a_link_or_a_command_that_leads_nowhere_is_named(self):
        # Why on text of its own: a check that finds nothing in the real pages could be one that looks at nothing.
        page = ("# Here\n[a](gone.md) [b](#gone) [c](docs/manual.md#gone) [d](#here) [e](README.md)\n"
                "`install.py --gone` `-Gone` `pwsh -File .\\install.ps1 -Nothing` `python tests/gone.py`\n"
                "`python -m unittest tests.test_setup_guide.Gone` `/setup:gone`\n"
                "```\n# a comment\npython install.py --lost\n```\n[f](#a-comment)\n")
        self.assertEqual(broken_links("README.md", page),
                         ["gone.md", "#gone", "docs/manual.md#gone", "#a-comment"])
        self.assertEqual(sorted(broken_commands(page, self.options, self.flags, self.files)),
                         sorted(["--lost", "--gone", "-Gone", "-Nothing", "tests/gone.py",
                                 "tests.test_setup_guide Gone", "/setup:gone"]))


class FilesTest(InstallerTest):
    PARTS = ("lead", "rules", "settings")  # those that write the files it names on the PC

    def test_each_file_it_names_exists(self):
        self.pc.put(".claude/CLAUDE.md", "the person's own\n")
        ran = self.pc.install("--replace-existing")  # which makes the backups too
        self.assertEqual(ran.code, 0, ran)
        named = files_named()
        self.assertLessEqual({"install.py", "~/.claude/claude-setup.json"}, named)
        self.assertEqual([file for file in sorted(named) if not (
            self.pc.home / file[2:] if file.startswith("~/") else ROOT / file).exists()], [])

    def test_each_link_leads_to_a_heading_of_its_own(self):
        headings = {re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")
                    for heading in re.findall(r"(?m)^#+ (.*)$", guide())}
        links = re.findall(r"\]\(#([^)]*)\)", guide())
        self.assertTrue(links)
        self.assertEqual({*links} - headings, set())
