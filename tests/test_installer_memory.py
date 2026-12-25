"""The new installer's shared memory and keybindings (#529, spec #512), at its command line: what the PCs share through the
synced folder the person chose. The scratch PC is tests/installer_harness.py's, and its synced folder, ~/Synced, is one of
no service in particular. What is said here of Claude Code was seen on 2.1.357 (2026-12-23), started signed out on a
scratch config: its debug log names the memory folder it takes."""
import functools
import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from installer_harness import WINDOWS, InstallerTest


def units(text):
    """The UTF-16 units of text, which JavaScript, and so Claude Code, counts and hashes by."""
    data = text.encode("utf-16-le")
    return [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]


def engine_key(root):
    """The folder in ~/.claude/projects Claude Code keeps a project's sessions and memory in. Past 200 characters it is
    cut there and ends in java_hash() of the path, in base 36: so it was for three paths, one with an emoji in it."""
    key = "".join(chr(unit) if unit < 128 and chr(unit).isalnum() else "-" for unit in units(str(root)))
    if len(key) <= 200:
        return key
    left, digits = abs(java_hash(str(root))), ""
    while left:
        left, digit = divmod(left, 36)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"[digit] + digits
    return key[:200] + "-" + digits


def java_hash(text):
    """What Java's String.hashCode() gives."""
    return functools.reduce(lambda sofar, unit: (sofar * 31 + unit + 2**31) % 2**32 - 2**31, units(text), 0)


class SyncedTest(InstallerTest):
    def setUp(self):
        super().setUp()
        self.synced = self.pc.home / "Synced"

    def files(self, top):
        """Every file under top, by its path from there, to its text."""
        return {path.relative_to(top).as_posix(): path.read_bytes().decode("utf-8")
                for path in top.rglob("*") if path.is_file()}

    def backups(self):
        """The text of each file in the backups."""
        return sorted(self.files(self.pc.home / ".claude/backups").values())

    def installed(self, *args, **how):
        ran = self.pc.install(*args, **how)
        self.assertEqual(ran.code, 0, ran)
        return ran


class MemoryTest(SyncedTest):
    PARTS = ("memory",)

    def setUp(self):
        super().setUp()
        self.shared = self.synced / "memory"
        self.local = self.pc.clone / ".claude/settings.local.json"

    def memory(self, files, clone=None):
        """Give the clone, this one by default, memory where Claude Code keeps it when no setting says otherwise."""
        at = self.pc.home / ".claude/projects" / engine_key(clone or self.pc.clone) / "memory"
        for name, text in files.items():
            self.pc.put(name, text, under=at)
        return at

    def settings(self):
        return json.loads(self.local.read_text("utf-8"))


class FirstSyncTest(MemoryTest):
    """What the clone remembers so far goes into the synced folder, and its sessions go on from there."""

    def test_the_clones_memory_is_copied_in_and_its_sessions_pointed_there(self):
        held = {"MEMORY.md": "- [A](a.md) \u2014 a\n", "a.md": "a\r\n", "topics/b.md": "b\n"}
        old = self.memory(held)
        os.utime(old / "a.md", (1_700_000_000, 1_700_000_000))
        self.installed()
        self.assertEqual(self.files(self.shared), held)
        self.assertEqual(self.files(old), held)  # left where it was
        # Claude Code tells a session how old a memory is by its file's time.
        self.assertEqual((self.shared / "a.md").stat().st_mtime, 1_700_000_000)
        self.assertEqual(self.settings(), {"autoMemoryDirectory": str(self.shared)})

    def test_nothing_the_other_pcs_wrote_is_overwritten(self):
        self.memory({"MEMORY.md": "- [A](a.md) \u2014 a\n- [B](b.md) \u2014 b\n- [B2](./b.md#why) \u2014 why\n- [C](c.md) \u2014 c\n\n",
                     "a.md": "same\r\n", "b.md": "mine\n", "c.md": "new\n"})
        for name, text in {"MEMORY.md": "# Memory\n- [A](a.md) \u2014 a\n- [B](b.md) \u2014 b\n", "a.md": "same\n",
                           "b.md": "theirs\n"}.items():
            self.pc.put(name, text, under=self.shared)
        ran = self.installed()
        # Line ends make no difference. A file that differs is kept as both, and this PC's lines lead to this PC's copy.
        self.assertEqual(self.files(self.shared), {
            "MEMORY.md": "# Memory\n- [A](a.md) \u2014 a\n- [B](b.md) \u2014 b\n- [B](b-DESK.md) \u2014 b\n"
                         "- [B2](./b-DESK.md#why) \u2014 why\n- [C](c.md) \u2014 c\n",
            "a.md": "same\n", "b.md": "theirs\n", "b-DESK.md": "mine\n", "c.md": "new\n"})
        self.assertIn("b-DESK.md", ran.out)
        # install.ps1 on a PC that has not moved reads this list, and writes to it.
        [line] = (self.synced / "memory-clashes.txt").read_text("utf-8").splitlines()
        self.assertRegex(line, r"^b-DESK\.md\tb\.md\tDESK\t\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")

    def test_names_that_differ_in_case_alone_are_one_file(self):
        # As they are on Windows and macOS (#147): a link need not be written as its file is, and a Linux PC must not put
        # a second file beside one that only a Linux PC can tell from it.
        self.memory({"MEMORY.md": "- [B](B.MD) \u2014 b\n- [T](topic.md) \u2014 t\n- [N](notes) \u2014 n\n", "b.md": "mine\n",
                     "topic.md": "same\n", "notes": "mine\n"})
        for name, text in {"b.md": "theirs\n", "Topic.md": "same\n", "Notes": "theirs\n"}.items():
            self.pc.put(name, text, under=self.shared)
        self.installed()
        self.assertEqual(self.files(self.shared), {
            "MEMORY.md": "- [B](b-DESK.md) \u2014 b\n- [T](Topic.md) \u2014 t\n- [N](notes-DESK) \u2014 n\n",
            "b.md": "theirs\n", "b-DESK.md": "mine\n", "Topic.md": "same\n", "Notes": "theirs\n", "notes-DESK": "mine\n"})

    def test_an_index_whose_name_is_written_otherwise_is_the_index_still(self):
        for mine, theirs in (("memory.md", "MEMORY.md"), ("MEMORY.md", "Memory.md"), ("memory.md", None)):
            with self.subTest((mine, theirs)):
                self.pc = self.make_pc(self.PARTS)
                self.shared = self.pc.home / "Synced/memory"
                self.memory({mine: "- [A](a.md)\n", "a.md": "a\n"})
                if theirs:
                    self.pc.put(theirs, "- [B](b.md)\n", under=self.shared)
                self.installed()
                index = "- [B](b.md)\n- [A](a.md)\n" if theirs else "- [A](a.md)\n"
                self.assertEqual(self.files(self.shared), {theirs or "MEMORY.md": index, "a.md": "a\n"})

    @unittest.skipUnless(sys.platform == "linux", "only Linux keeps two files whose names differ in case alone")
    def test_a_link_written_as_one_file_is_never_led_to_another(self):
        self.memory({"MEMORY.md": "- [1](x.md) \u2014 1\n- [2](X.md) \u2014 2\n", "x.md": "one\n", "X.md": "two\n"})
        self.installed()
        self.assertEqual(self.files(self.shared), {"MEMORY.md": "- [1](x-DESK.md) \u2014 1\n- [2](X.md) \u2014 2\n",
                                                   "X.md": "two\n", "x-DESK.md": "one\n"})

    def test_the_clones_other_settings_stay_and_the_file_is_backed_up(self):
        held = '{"permissions": {"allow": ["Bash(ls)"]}, "x": []}'
        self.pc.put(self.local.name, held, under=self.local.parent)
        self.installed()
        self.assertEqual(self.settings(), {**json.loads(held), "autoMemoryDirectory": str(self.shared)})
        self.assertEqual(self.backups(), [held])
        self.pc.put(self.local.name, "\n", under=self.local.parent)  # an empty file holds nothing to lose
        self.installed()
        self.assertEqual(self.settings(), {"autoMemoryDirectory": str(self.shared)})

    def test_a_clone_that_is_there_already_is_left_alone(self):
        # As on a PC that moves over from install.ps1: the same folder, whichever way it is written.
        self.memory({"stale.md": "written before the first sync\n"})
        self.pc.put("a.md", "a\n", under=self.shared)
        for value in (str(self.shared), "~/Synced/memory", str(self.shared) + os.sep):
            with self.subTest(value):
                settings = self.pc.put(self.local.name, json.dumps({"autoMemoryDirectory": value}), under=self.local.parent)
                before = settings.read_bytes()
                self.installed()
                self.assertEqual((settings.read_bytes(), self.files(self.synced)), (before, {"memory/a.md": "a\n"}))

    def test_a_run_from_a_worktree_shares_the_main_checkouts_memory(self):
        # Claude Code keeps the sessions of a clone's worktrees by the main checkout's path.
        tree = self.pc.folder / "tree"
        self.pc.git("worktree", "add", "-q", "-b", "work", tree)
        self.memory({"a.md": "a\n"})
        self.installed("--any-checkout", clone=tree)
        self.assertEqual(self.files(self.shared), {"a.md": "a\n"})
        self.assertEqual(self.settings(), {"autoMemoryDirectory": str(self.shared)})
        self.assertFalse((tree / ".claude").exists())

    def test_a_clone_that_tracks_its_local_settings_is_left_alone(self):
        self.pc.put(self.local.name, "{}", under=self.local.parent)
        self.pc.git("add", "-f", self.local)
        self.pc.commit()
        self.memory({"a.md": "a\n"})
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Shared memory: .*git rm --cached \.claude/settings\.local\.json")
        self.assertEqual((self.pc.git("status", "--porcelain"), self.settings(), self.shared.exists()), ("", {}, False))

    def test_a_run_cut_off_before_its_end_starts_over_and_doubles_nothing(self):
        self.memory({"MEMORY.md": "- [B](b.md)\n", "b.md": "mine\n"})
        self.pc.put("b.md", "theirs\n", under=self.shared)
        self.installed()
        before = self.files(self.synced)
        self.assertIn("memory/b-DESK.md", before)
        self.local.unlink()  # the last thing a run writes
        self.installed()
        self.assertEqual(self.files(self.synced), before)
        self.assertEqual(self.settings(), {"autoMemoryDirectory": str(self.shared)})
        self.memory({"b.md": "mine, changed since\n"})  # a session that wrote on after the run was cut off
        self.local.unlink()
        self.installed()
        self.assertEqual(self.files(self.shared)["b-DESK-2.md"], "mine, changed since\n")
        self.assertEqual(self.files(self.shared)["b-DESK.md"], "mine\n")

    def test_a_second_run_changes_nothing_and_takes_nothing_from_the_old_folder(self):
        self.memory({"a.md": "a\n"})
        self.installed()
        self.memory({"a.md": "a, written by a session that was still open\n", "late.md": "late\n"})
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_a_check_writes_nothing(self):
        self.memory({"a.md": "a\n"})
        for _ in range(2):  # before an install and after one
            before = self.pc.snapshot()
            self.pc.install("--check")
            self.assertUnchanged(before)
            self.installed()

    def test_no_synced_folder_leaves_the_memory_where_it_is(self):
        self.memory({"a.md": "a\n"})
        self.installed()
        self.pc.choose(syncedFolder=None)
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)
        self.assertEqual([row["name"] for row in self.pc.checked()["rows"]], ["Per-PC config"])


class SyncedFolderTest(MemoryTest):
    """The folder the person names, which their sync service makes on each PC."""

    def test_enter_at_its_question_is_no_synced_folder(self):
        self.pc.never_chose()
        self.pc.install(typed=[str(self.pc.projects), ""])
        self.assertIsNone(self.pc.choices()["syncedFolder"])

    def test_a_folder_claude_code_would_take_no_memory_in_is_refused(self):
        # It ignores a network path, so a clone pointed there would keep its memory on the PC and nobody would know.
        for folder in ("\\\\nas\\claude", "//nas/claude", "\\\\?\\" + str(self.synced)) if WINDOWS else ("//nas/claude",):
            with self.subTest(folder):
                ran = self.pc.install("--synced-folder", folder)
                self.assertEqual(ran.code, 2, ran)
                self.assertIn("network path", ran.err)
        self.assertEqual(self.pc.choices()["syncedFolder"], str(self.synced))

    def test_a_folder_whose_own_is_not_there_is_not_made(self):
        # The service is not set up here, or its drive is away: what went in would never reach another PC.
        self.memory({"a.md": "a\n"})
        self.pc.choose(syncedFolder=str(self.pc.home / "Dropbox/Claude"))
        ran = self.pc.install()
        self.assertEqual(ran.code, 1, ran)
        self.assertRegex(ran.out, r"(?m)^  - Shared memory: ~/Dropbox/Claude .*~/Dropbox is not there")
        self.assertFalse((self.pc.home / "Dropbox").exists() or self.local.exists())


class MemoryRowsTest(MemoryTest):
    """What a check says of the synced folder and of this clone's memory."""

    def said(self, name):
        row = self.pc.row(name)
        return row["status"], row["actual"]

    def test_the_rows_say_whether_the_clone_shares_its_memory(self):
        self.assertEqual((self.said("Synced folder"), self.said("Shared memory")),
                         (("FAIL", "not there"), ("FAIL", "its memory is in ~/.claude/projects/%s/memory"
                                                  % engine_key(self.pc.clone))))
        self.installed()
        self.assertEqual((self.said("Synced folder"), self.said("Shared memory")), (("ok", "there"), ("ok", "it does")))
        self.pc.put(self.local.name, '{"autoMemoryDirectory": "~/elsewhere"}', under=self.local.parent)
        self.assertEqual(self.said("Shared memory"), ("FAIL", "its memory is in ~/elsewhere"))

    def test_settings_that_cannot_be_read_are_a_row_of_their_own(self):
        # As a file cut off half way is, or one edited into broken JSON (#147): the other rows still stand.
        self.synced.mkdir()
        for text in ('{"autoMemoryDirectory": ', "[]"):
            with self.subTest(text):
                self.pc.put(self.local.name, text, under=self.local.parent)
                status, actual = self.said("Shared memory")
                self.assertEqual((status, self.said("Synced folder")), ("FAIL", ("ok", "there")))
                self.assertRegex(actual, "^unreadable: .*settings.local.json")
                ran = self.pc.install()
                self.assertEqual((ran.code, self.local.read_text()), (1, text), ran)

    def test_a_tracked_file_is_repaired_by_hand(self):
        self.pc.put(self.local.name, "{}", under=self.local.parent)
        self.pc.git("add", "-f", self.local)
        row = self.pc.row("Shared memory")
        self.assertEqual(row["status"], "FAIL")
        self.assertIn("git rm --cached .claude/settings.local.json", row["repair"])

    def test_a_clone_whose_worktrees_do_not_get_the_settings_is_named(self):
        # A session in a worktree reads that worktree's own, which Claude Code copies there only when .worktreeinclude
        # has them.
        self.installed()
        for text, status in (("# none\n", "kept"), ("*.local.json\n", "ok"), (None, "kept")):
            with self.subTest(text):
                if text is None:
                    (self.pc.clone / ".worktreeinclude").unlink()
                else:
                    self.pc.put(".worktreeinclude", text, under=self.pc.clone)
                said = self.said("Shared memory")
                self.assertEqual(said[0], status, said)
                self.assertEqual("worktrees" in said[1], status == "kept", said)

    def test_a_file_kept_twice_is_named_until_someone_merges_the_two(self):
        self.memory({"sub/b.md": "mine\n"})
        self.pc.put("sub/b.md", "theirs\n", under=self.shared)
        self.pc.put("feedback.md", "a\n", under=self.shared)
        self.pc.put("feedback-tests.md", "a memory of its own\n", under=self.shared)
        # install.ps1's, on another PC, with Windows' slashes
        self.pc.put("sub/c-LAPTOP.md", "c\n", under=self.shared)
        self.pc.put("memory-clashes.txt", "sub\\c-LAPTOP.md\tsub\\c.md\tLAPTOP\t2026-11-01T10:00:00\n", under=self.synced)
        self.installed()
        said = ("memory/sub/b-DESK.md (this and sub/b.md differ, from DESK)",
                "memory/sub/c-LAPTOP.md (this and sub/c.md differ, from LAPTOP)")
        self.assertEqual(self.said("Memory conflicts"), ("kept", "; ".join(said)))
        (self.shared / "sub/b-DESK.md").unlink()
        (self.shared / "sub/c-LAPTOP.md").unlink()
        self.assertEqual(self.said("Memory conflicts"), ("ok", "none"))

    def test_only_onedrives_own_copies_count_as_conflicts(self):
        # Another service names its own otherwise, so there such a name is a memory like any.
        self.pc.put("a.md", "a\n", under=self.shared)
        self.pc.put("a-DESK.md", "a, once more\n", under=self.shared)
        self.installed()
        self.assertEqual(self.said("Memory conflicts"), ("ok", "none"))


class OneDriveTest(MemoryTest):
    """A synced folder in OneDrive, the one service whose online-only files and conflict copies are handled."""

    def setUp(self):
        super().setUp()
        self.drive = self.pc.home / "OneDrive"
        self.synced, self.shared = self.drive / "Claude", self.drive / "Claude/memory"
        self.drive.mkdir()
        self.pc.choose(syncedFolder=str(self.synced))
        # Windows' own, which the scratch PC's PATH has not
        self.pc.fake("attrib", "import os, subprocess\nsys.exit(subprocess.run([os.path.join(os.environ['SYSTEMROOT'], "
                     "'System32', 'attrib.exe'), *args]).returncode)")

    def pinned(self, path):
        return bool(path.stat().st_file_attributes & 0x80000)  # Explorer's "Always keep on this device"

    @unittest.skipUnless(WINDOWS, "only Windows' OneDrive takes its word from a file's attributes")
    def test_the_folder_is_kept_on_the_device(self):
        self.pc.put("Claude/memory/theirs.md", "theirs\n", under=self.drive)
        self.pc.put("else.md", "the person's\n", under=self.drive)
        self.assertEqual(self.pc.row("Synced folder")["actual"], "there, but OneDrive may take its files off this PC")
        self.memory({"a.md": "a\n"})
        self.installed()
        self.assertEqual(self.pc.row("Synced folder")["status"], "ok")
        for path, kept in ((self.synced, True), (self.shared, True), (self.shared / "theirs.md", True),
                           (self.drive, False), (self.drive / "else.md", False)):
            self.assertEqual(self.pinned(path), kept, path)
        calls = len(self.pc.calls("attrib"))
        self.installed()
        self.assertEqual(len(self.pc.calls("attrib")), calls)
        subprocess.run([os.path.join(os.environ["SYSTEMROOT"], "System32", "attrib.exe"), "-P", str(self.synced)], check=True)
        self.installed()  # the clone shares already, and the folder is still put right
        self.assertTrue(self.pinned(self.synced))

    @unittest.skipUnless(WINDOWS, "only Windows' OneDrive takes its word from a file's attributes")
    def test_onedrive_is_told_by_its_variable_or_by_its_folders_name(self):
        for folder, env, kept in (("Moved", {"OneDrive": str(self.pc.home / "Moved")}, True),
                                  ("OneDrive - A Company", {}, True), ("OneDriveNot", {}, False)):
            with self.subTest(folder):
                at = self.pc.home / folder / "Claude"
                at.parent.mkdir()
                self.pc.choose(syncedFolder=str(at))
                self.installed(env=env)
                self.assertEqual(self.pinned(at), kept)

    def test_a_copy_onedrive_kept_of_a_file_two_pcs_changed_is_named(self):
        files = {"memory/a.md": "a\n", "memory/a-DESK.md": "a, here\n", "memory/sub/b.md": "b\n",
                 "memory/sub/b-LAP-TOP.md": "b, there\n", "keybindings.json": "{}", "keybindings-DESK.json": "{} ",
                 "memory-clashes.txt": "gone-LAP-TOP.md\tgone.md\tLAP-TOP\t2026-11-01T10:00:00\n",
                 # memories of their own: no PC of that name is known, or there is no file they could be a copy of
                 "memory/a-tests.md": "x\n", "memory/lone-DESK.md": "x\n",
                 "mine.txt": "the person's own", "mine-DESK.txt": "the person's own"}
        for name, text in files.items():
            self.pc.put(name, text, under=self.synced)
        self.installed()
        row = self.pc.row("Memory conflicts")
        self.assertEqual((row["status"], row["actual"].split("; ")), ("kept", [
            "keybindings-DESK.json (OneDrive's copy of keybindings.json)", "memory/a-DESK.md (OneDrive's copy of a.md)",
            "memory/sub/b-LAP-TOP.md (OneDrive's copy of b.md)"]))
        self.assertEqual(self.files(self.synced), files)  # merging the two is the person's


class NamedFolderTest(MemoryTest):
    """A clone whose memory a setting keeps elsewhere, autoMemoryDirectory: copied from where Claude Code reads it."""

    def setUp(self):
        super().setUp()
        self.memory({"default.md": "the default folder's\n"})
        for folder in (self.pc.home, self.pc.folder):
            self.pc.put("named/named.md", "the named folder's\n", under=folder)

    def copied(self, local=None, user=None):
        """What an install copies in, on a PC where the clone's settings and the person's name these folders."""
        for path, value in ((self.local, local), (self.pc.home / ".claude/settings.json", user)):
            path.unlink(missing_ok=True)
            if value is not None:
                self.pc.put(path.name, json.dumps({"autoMemoryDirectory": value, "x": 1}), under=path.parent)
        shutil.rmtree(self.synced, ignore_errors=True)
        self.installed()
        self.assertEqual(self.settings()["autoMemoryDirectory"], str(self.shared))
        return list(self.files(self.shared))

    def test_memory_comes_from_the_folder_a_setting_names(self):
        named = str(self.pc.home / "named")
        nowhere = str(self.pc.home / "nowhere")
        values = [named, named + os.sep, "~/named", "~/a/../named", os.path.join(named, "..", "named")]
        if WINDOWS:
            values += [named[2:], named.replace("\\", "/")]  # the first is on the drive the clone is on
        for value in values:
            with self.subTest(value):
                self.assertEqual(self.copied(local=value, user=nowhere), ["named.md"])
                self.assertEqual(self.copied(user=value), ["named.md"])
        self.assertEqual(self.copied(local=5, user=named), ["named.md"])  # Claude Code drops a value that is no text

    def test_a_value_claude_code_rejects_is_never_copied_from(self):
        # Each of these but the last leads to a folder of the scratch PC that holds a file, so a wrong word on one copies
        # that file alone. Claude Code then keeps the memory in the clone's default folder, whatever the person's own
        # settings name.
        decoy = str(self.pc.folder / "named")
        values = ["~/../named", "named", "./named", ""]
        if WINDOWS:
            values += ["~\\..\\named", decoy[:2] + "named", "\\\\?\\" + decoy, "//?/" + decoy.replace("\\", "/")]
        else:
            values += ["/" + decoy]
        for value in values:
            with self.subTest(value):
                self.assertEqual(self.copied(local=value, user=str(self.pc.home / "named")), ["default.md"])
                self.assertEqual(self.copied(user=value), ["default.md"])

    def test_a_drive_or_its_root_is_never_copied_from(self):
        drive = self.pc.home.drive
        values = [drive + "\\", drive, drive + "/", drive + "\\x\\..", "\\", "/", "\\\\127.0.0.1\\none\\memory", "~/", "~/."]
        for value in values if WINDOWS else ["/", "//", "/x/..", "~/", "~/."]:
            with self.subTest(value):
                self.assertEqual(self.copied(local=value), ["default.md"])
                self.assertEqual(self.copied(user=value), ["default.md"])

    def test_a_folder_that_holds_the_home_is_never_copied_and_the_clone_stays_as_it_is(self):
        # Claude Code takes such a value, so there the memory is; but nobody means to share all else that is there.
        for value in (str(self.pc.folder), str(self.pc.home)):
            with self.subTest(value):
                settings = self.pc.put(self.local.name, json.dumps({"autoMemoryDirectory": value}), under=self.local.parent)
                before = settings.read_text()
                ran = self.pc.install()
                self.assertEqual(ran.code, 1, ran)
                self.assertRegex(ran.out, r"(?m)^  - Shared memory: .* holds far more than a clone's memory")
                self.assertEqual(settings.read_text(), before)
                self.assertFalse(self.shared.exists())


class OtherCloneTest(MemoryTest):
    """A clone that is not the installer's own: what a part gets from installer/memory.py for one of the person's."""

    OTHERS = """
from pathlib import Path

from .. import memory
from ..part import Part
from ..synced import SYNCED_FOLDER


class Others(Part):
    name = "Others"
    order = 80
    options = (SYNCED_FOLDER,)

    def clones(self, run):
        return [Path(line) for line in (run.home / "clones.txt").read_text("utf-8").splitlines()]

    def install(self, run):
        for clone in self.clones(run):
            memory.share(run, clone)

    def rows(self, run):
        return [memory.row(run, clone, "Memory of " + clone.name) for clone in self.clones(run)]


PART = Others()
"""

    def setUp(self):
        super().setUp()
        self.pc.put("installer/parts/others.py", self.OTHERS, under=self.pc.clone)
        self.others()

    def others(self, *clones):
        self.pc.put("clones.txt", "".join("%s\n" % clone for clone in clones))

    def clone(self, name):
        """A clone in the projects folder."""
        at = self.pc.projects / name
        at.mkdir()
        self.pc.git("init", "-q", at=at)
        return at

    def held(self, clone):
        return json.loads((clone / ".claude/settings.local.json").read_text("utf-8"))

    def excluded(self, clone):
        """The lines the clone's own exclude file has, without git's comments."""
        lines = (clone / ".git/info/exclude").read_text("utf-8").splitlines()
        return [line for line in lines if not line.startswith("#")]

    def test_git_does_not_see_the_settings_wherever_in_its_repository_the_project_is(self):
        # A project may be a folder of a larger repository (#147), and its name may hold what a gitignore file reads as
        # a pattern.
        repo = self.clone("repo")
        for name in ("", "sub", "a [b] #c", "!d/e"):
            with self.subTest(name):
                project = repo / name
                project.mkdir(parents=True, exist_ok=True)
                self.others(project)
                self.installed()
                self.assertEqual(self.held(project), {"autoMemoryDirectory": str(self.shared)})
                self.assertEqual(self.pc.git("status", "--porcelain", "--untracked-files=all", at=repo), "")
        lines = self.excluded(repo)
        (repo / "sub/.claude/settings.local.json").unlink()
        self.others(repo / "sub")
        self.installed()
        self.assertEqual((len(lines), self.excluded(repo)), (4, lines))  # each line once

    def test_a_repository_that_ignores_the_settings_gets_no_line_of_its_own(self):
        repo = self.clone("repo")
        self.pc.put(".gitignore", "*.local.json\n", under=repo)
        self.others(repo)
        self.installed()
        self.assertEqual(self.excluded(repo), [])

    def test_the_line_goes_under_what_the_exclude_file_holds(self):
        repo = self.clone("repo")
        self.pc.put(".git/info/exclude", "mine", under=repo)  # with no line end
        self.others(repo)
        self.installed()
        self.assertEqual(self.excluded(repo), ["mine", "/.claude/settings.local.json"])

    def test_one_clone_that_cannot_be_read_takes_no_other_row_away(self):
        good, broken = self.clone("good"), self.clone("broken")
        self.others(good)
        self.installed()
        self.pc.put(".worktreeinclude", ".claude/settings.local.json\n", under=good)
        self.pc.put(".claude/settings.local.json", "{", under=broken)
        self.others(broken, good)
        self.assertEqual([self.pc.row("Memory of " + name)["status"] for name in ("broken", "good")], ["FAIL", "ok"])
        self.assertRegex(self.pc.row("Memory of broken")["actual"], "^unreadable: .*settings.local.json")

    def test_a_folder_that_is_no_clone_shares_its_memory_too(self):
        folder = self.pc.projects / "plain"
        folder.mkdir()
        self.memory({"a.md": "a\n"}, folder)
        self.others(folder)
        self.installed()
        self.assertEqual(self.files(self.shared), {"a.md": "a\n"})
        self.assertEqual(self.files(folder).keys(), {".claude/settings.local.json"})

    def test_the_memory_of_a_clone_with_a_long_path_is_found(self):
        self.assertEqual((java_hash("hello"), java_hash("\U0001F600")), (99162322, 1772899))  # as Java has them
        for name, length in (("short", 0), ("\U0001F600", 200), ("\U0001F600", 205)):
            with self.subTest(length):
                clone = self.clone(name + "x" * (length - len(units(str(self.pc.projects / name)))))
                self.memory({"%d.md" % length: "a\n"}, clone)
                self.others(clone)
                self.installed()
                self.assertIn("%d.md" % length, self.files(self.shared))
                self.assertEqual(self.held(clone), {"autoMemoryDirectory": str(self.shared)})


class KeybindingsTest(SyncedTest):
    PARTS = ("keybindings",)
    # A file for each system, as Ctrl on one is not Cmd on another. Windows' has the name install.ps1 gave it.
    SHARED = {"win32": "keybindings.json", "darwin": "keybindings.macos.json"}.get(sys.platform, "keybindings.linux.json")

    def setUp(self):
        super().setUp()
        self.look()

    def look(self):
        """Take self.pc's two files, on a PC whose synced folder is there."""
        self.synced = self.pc.home / "Synced"
        self.here, self.there = self.pc.home / ".claude/keybindings.json", self.synced / self.SHARED
        self.synced.mkdir()

    def write(self, path, text, at):
        """path holding text, last changed at seconds after some hour of the past."""
        path.write_bytes(text.encode("utf-8"))
        os.utime(path, (1.7e9 + at, 1.7e9 + at))

    def both(self):
        """The two files' text, None for one that is not there."""
        return tuple(path.read_text("utf-8") if path.exists() else None for path in (self.here, self.there))

    def test_the_one_side_that_has_them_gives_them_to_the_other(self):
        self.write(self.here, "mine", 0)
        self.assertEqual(self.pc.row("Keybindings sync")["status"], "kept")  # the next install's, and nothing is wrong
        self.installed()
        self.assertEqual(self.both(), ("mine", "mine"))
        self.assertEqual((self.pc.row("Keybindings sync")["status"], self.pc.row("Keybindings sync")["actual"]), ("ok", "the same"))
        self.here.unlink()
        self.installed()
        self.assertEqual(self.both(), ("mine", "mine"))

    def test_no_side_has_any(self):
        self.installed()
        self.assertEqual(self.both(), (None, None))
        self.assertEqual(self.pc.row("Keybindings sync")["status"], "ok")

    def test_another_systems_are_never_taken_nor_touched(self):
        others = {"keybindings.json", "keybindings.macos.json", "keybindings.linux.json"} - {self.SHARED}
        for name in others:
            self.pc.put(name, "another system's", under=self.synced)
        self.installed()
        self.assertEqual(self.both(), (None, None))
        self.write(self.here, "mine", 0)
        self.installed()
        self.assertEqual(self.files(self.synced), {**dict.fromkeys(others, "another system's"), self.SHARED: "mine"})

    def test_the_first_time_the_one_changed_last_wins_once_the_person_agrees(self):
        for here, there, wins in ((5, 9, "theirs"), (9, 5, "mine"), (5, 5, "mine")):
            with self.subTest((here, there)):
                self.pc = self.make_pc(self.PARTS)
                self.look()
                self.write(self.here, "mine", here)
                self.write(self.there, "theirs", there)
                self.assertEqual(self.pc.install().code, 1)  # as for any file of theirs it would replace
                self.assertEqual(self.both(), ("mine", "theirs"))
                self.installed("--replace-existing")
                self.assertEqual(self.both(), (wins, wins))
                self.assertEqual(self.backups(), ["mine" if wins == "theirs" else "theirs"])
                # Both have the time it was changed at, by which another PC's is judged.
                self.assertEqual({path.stat().st_mtime for path in (self.here, self.there)}, {1.7e9 + max(here, there)})

    def test_the_side_changed_since_wins_whatever_the_clocks_say(self):
        # Two PCs' clocks differ (#147): one that is behind writes a new file with an old time.
        self.write(self.here, "first", 5)
        self.installed()
        self.write(self.there, "from a PC whose clock is behind", 1)
        self.installed()
        self.assertEqual(self.both(), ("from a PC whose clock is behind",) * 2)
        self.write(self.here, "from this one, once it was put back", 0)
        self.installed()
        self.assertEqual(self.both(), ("from this one, once it was put back",) * 2)

    def test_where_both_changed_since_the_later_wins_and_the_other_is_backed_up(self):
        self.write(self.here, "first", 5)
        self.installed()
        self.write(self.here, "mine", 20)
        self.write(self.there, "theirs", 30)
        self.installed()
        self.assertEqual(self.both(), ("theirs", "theirs"))
        self.assertEqual(self.backups(), ["mine"])

    def test_a_second_run_changes_nothing(self):
        self.write(self.here, "mine", 0)
        self.installed()
        before = self.pc.snapshot()
        self.installed()
        self.assertUnchanged(before)

    def test_a_synced_folder_that_cannot_be_there_is_not_made(self):
        self.write(self.here, "mine", 0)
        self.pc.choose(syncedFolder=str(self.pc.home / "Dropbox/Claude"))
        self.assertEqual(self.pc.install().code, 1)
        self.assertFalse((self.pc.home / "Dropbox").exists())
        self.assertEqual(self.pc.row("Keybindings sync")["status"], "FAIL")

    def test_they_are_never_removed_as_files_the_setup_dropped(self):
        # They are the person's own, wherever their choices put them (#554).
        for how in ("another synced folder", "no synced folder", "a folder that is away"):
            with self.subTest(how):
                self.pc = self.make_pc(self.PARTS)
                self.look()
                cloud = self.pc.home / "Cloud"
                self.synced, self.there = cloud / "Synced", cloud / "Synced" / self.SHARED
                self.synced.mkdir(parents=True)
                self.pc.choose(syncedFolder=str(self.synced))
                self.write(self.here, "mine", 0)
                self.installed()
                self.assertEqual(self.both(), ("mine", "mine"))
                if how == "another synced folder":
                    self.installed("--synced-folder", str(self.pc.home / "Other"))
                    self.assertEqual((self.pc.home / "Other" / self.SHARED).read_text(), "mine")
                    self.installed()
                elif how == "no synced folder":
                    self.installed("--no-synced-folder")
                    self.installed()
                else:
                    cloud.rename(self.pc.home / "away")
                    self.assertEqual(self.pc.install().code, 1)
                    self.assertEqual(self.here.read_text(), "mine")
                    (self.pc.home / "away").rename(cloud)
                    self.installed()
                self.assertEqual(self.both(), ("mine", "mine"))
                self.assertEqual(self.backups(), [])

    def test_no_synced_folder_leaves_them_alone(self):
        self.write(self.here, "mine", 0)
        self.pc.choose(syncedFolder=None)
        self.installed()
        self.assertEqual(self.both(), ("mine", None))
        self.assertEqual([row["name"] for row in self.pc.checked()["rows"]], ["Per-PC config"])


if __name__ == "__main__":
    unittest.main()
