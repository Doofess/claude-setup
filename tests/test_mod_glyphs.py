"""The session-cards mod spells every private-use glyph as an escape (#238).
The Edit tool cannot match a line holding a literal Nerd Font glyph, so a builder fell back to a script, which skips
the after-edit lint (wiki SIM 0033). Written as `\\u{...}`, every line stays editable. The mod's own harness cannot
hold this: it sees the transpiled module, where an escape is already the literal character (owner, 2026-12-13)."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.path.join(ROOT, "mods", "session-cards")
FOLDERS = ("hooks", "tests")   # the hook sources and the tests that hold the glyphs they draw

# The Basic Multilingual Plane's private-use area and the two supplementary private-use planes (15 and 16).
PRIVATE_USE = re.compile("[-\U000f0000-\U000ffffd\U00100000-\U0010fffd]")


def literals():
    """Each literal private-use character in the two folders, as `path:line: U+XXXX`."""
    found = []
    for folder in FOLDERS:
        for base, _dirs, files in os.walk(os.path.join(MOD, folder)):
            for name in sorted(files):
                path = os.path.join(base, name)
                with open(path, encoding="utf-8") as f:
                    for number, line in enumerate(f, 1):
                        for char in PRIVATE_USE.findall(line):
                            found.append(f"{os.path.relpath(path, ROOT)}:{number}: U+{ord(char):04X}")
    return found


class ModGlyphTest(unittest.TestCase):
    def test_no_literal_private_use_glyph_in_the_hooks_or_their_tests(self):
        self.assertEqual(literals(), [], "write each as a \\u{...} escape, as ROBOT = '\\u{F06A9}' in register.tsx")

    def test_the_scan_reads_the_sources_it_guards(self):
        # A moved folder would leave the scan above with nothing to read, and so green.
        for folder, name in (("hooks", "register.tsx"), ("tests", "agents.test.tsx")):
            self.assertTrue(os.path.isfile(os.path.join(MOD, folder, name)), f"{folder}/{name} moved: point FOLDERS at it")


if __name__ == "__main__":
    unittest.main()
