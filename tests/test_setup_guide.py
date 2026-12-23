"""SETUP.md, the guide an agent sets a PC up by (#540, spec #512), held against the installer itself: what it names is what
install.py says and does on the scratch PC, tests/installer_harness.py's, with every part."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from installer_harness import EVERY_PART, ROOT, InstallerTest

# The other programs whose commands the guide gives: an option after one of these is that program's own.
OTHERS = ("brew", "claude", "curl", "gh", "git", "irm", "node", "python --version", "python3 --version", "sudo", "winget")
# A whole one: `--no-` alone, which the guide says of those that start so, is none.
OPTION = r"(?<![\w-])--[a-z]+(?:-[a-z]+)*(?![\w-])"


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
