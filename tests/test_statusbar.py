import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import statusbar


def hue_family(code):
    """Which of the six hues an SGR colour is (0 red, 1 yellow, 2 green, 3 cyan, 4 blue, 5 magenta): 31/91 and 33/93
    look alike in most schemes, and a 24-bit colour counts as the hue it is nearest."""
    if isinstance(code, int):
        return [None, 0, 2, 1, 4, 5, 3][code % 10]
    r, g, b = (int(x) / 255 for x in code.split(";")[2:])
    hi, lo = max(r, g, b), min(r, g, b)
    if hi == lo:
        return None
    h = (g - b) / (hi - lo) % 6 if hi == r else (b - r) / (hi - lo) + 2 if hi == g else (r - g) / (hi - lo) + 4
    return round(h) % 6


def github_checkout(test):
    """A folder with a git config whose origin is on GitHub, for a test that must not depend on the checkout it runs in."""
    folder = tempfile.mkdtemp()
    test.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    os.makedirs(os.path.join(folder, ".git"))
    with open(os.path.join(folder, ".git", "config"), "w", encoding="utf-8") as f:
        f.write('[remote "origin"]\n\turl = https://github.com/Doofess/claude-setup.git\n')
    return folder


class FormatTest(unittest.TestCase):
    def test_tokens(self):
        for n, s in [(950, "950"), (12_345, "12k"), (135_000, "135k"), (267_000, "267k"), (1_000_000, "1M"), (1_234_567, "1.2M")]:
            self.assertEqual(statusbar.fmt_tokens(n), s)

    def test_reset_times(self):
        now = 1_700_000_000
        self.assertEqual(statusbar.fmt_reset(now + 45 * 60, now), "→ 45m")
        self.assertEqual(statusbar.fmt_reset(now + 2 * 3600 + 10 * 60, now), "→ 2h10m")
        self.assertEqual(statusbar.fmt_reset(now + 3 * 86400 + 4 * 3600 + 20 * 60, now), "→ 3d4h")
        self.assertEqual(statusbar.fmt_reset(now + 5 * 86400 + 20 * 60, now), "→ 5d")  # no 0h

    def test_reset_already_passed(self):
        self.assertEqual(statusbar.fmt_reset(1_700_000_000 - 5, 1_700_000_000), "→now")

    def test_meter_fill_and_colour(self):
        # Solid blocks throughout: the filled part in the level colour, the unfilled part in a darker shade of it.
        fill, track = statusbar.level_colours(42)
        self.assertEqual(statusbar.meter(42, 8), statusbar.sgr(fill, "███") + statusbar.sgr(track, "█████"))
        for pct in (0, 42, 100):
            self.assertEqual(statusbar.plain(statusbar.meter(pct, 5)), "█████")
        self.assertEqual(statusbar.meter(0, 5), statusbar.sgr(statusbar.level_colours(0)[1], "█████"))

    def test_four_levels(self):
        # green below 50, yellow from 50, orange from 70, red from 90
        self.assertEqual(statusbar.level_colours(49), statusbar.LEVELS["green"])
        self.assertEqual(statusbar.level_colours(50), statusbar.LEVELS["yellow"])
        self.assertEqual(statusbar.level_colours(70), statusbar.LEVELS["orange"])
        self.assertEqual(statusbar.level_colours(90), statusbar.LEVELS["red"])
        # the orange level is Opus's Claude orange, its track a third as bright
        self.assertEqual(statusbar.LEVELS["orange"], (statusbar.CLAUDE_ORANGE, "38;2;72;40;29"))
        # the red level is the red of `bypass permissions on`, its track a third as bright
        self.assertEqual(statusbar.LEVELS["red"], (statusbar.ERROR_RED, "38;2;85;36;43"))
        self.assertEqual(len({v for v in statusbar.LEVELS.values()}), 4)

    def test_cells_ignores_colour_codes(self):
        self.assertEqual(statusbar.cells(statusbar.sgr(statusbar.BOLD, "Fable") + " · high"), 12)


class SpanTest(unittest.TestCase):
    # The overflow file carries each dropped piece as spans the mod can draw: text, a colour name or hex, bold.
    def test_spans_split_the_colour_runs(self):
        self.assertEqual(statusbar.spans("$" + statusbar.sgr(32, "1.23")), [
            {"text": "$", "colour": None, "bold": False}, {"text": "1.23", "colour": "green", "bold": False}])
        self.assertEqual(statusbar.spans(statusbar.sgr(1, statusbar.sgr(35, "Opus"))), [{"text": "Opus", "colour": "magenta", "bold": True}])
        self.assertEqual(statusbar.spans(statusbar.sgr(91, "x"))[0]["colour"], "redBright")
        self.assertEqual(statusbar.spans(statusbar.sgr("38;2;76;200;110", "x"))[0]["colour"], "#4cc86e")
        self.assertEqual(statusbar.spans(""), [])

    def test_underline_is_carried_only_where_set(self):
        self.assertEqual(statusbar.spans(statusbar.sgr(4, statusbar.sgr(33, "#12")) + "x"), [
            {"text": "#12", "colour": "yellow", "bold": False, "underline": True}, {"text": "x", "colour": None, "bold": False}])

    def test_adjacent_runs_in_one_style_merge(self):
        self.assertEqual(statusbar.spans(statusbar.sgr(32, "a") + statusbar.sgr(32, "b")), [{"text": "ab", "colour": "green", "bold": False}])


class CompactWindowTest(unittest.TestCase):
    # Engine 2.1.336, agent-wiki notes/claude-code/2026-12-04-auto-compact-window-parsing-2.md, sections 3 and 4: the
    # engine canonicalises the modelSettings key and the running model alike. The bar applies the owner's rule (#168):
    # lowercase both, strip [1m]/[2m] anywhere in any case, an entry applies when its key contains the running model's
    # id with no digit or version segment right after it, the canonical key wins, else the first in file order (see
    # ...-parsing-3.md below). Bare aliases (opus, sonnet) are a known limit.
    def model_window(self, key, model="claude-opus-5-5", others=None):
        entries = {key: {"autoCompactWindow": 200_000}, **(others or {})}
        return statusbar.compact_window(model, 1_000_000, {}, [{"modelSettings": entries}])

    def test_a_model_entry_applies_when_its_key_spells_the_running_model_another_way(self):
        for key, model in (
            ("claude-opus-5-5[1m]", "claude-opus-5-5"), ("claude-opus-5-5", "claude-opus-5-5[1m]"), ("[1m]", "[1m]"),
            ("claude-opus-5-5[1M]", "claude-opus-5-5"), ("claude-opus-5-5", "claude-opus-5-5[1M]"), ("[1M]", "[1m]"),
            ("claude-opus-5-5[2m]", "claude-opus-5-5"), ("claude-opus-5-5[1m", "claude-opus-5-5"),
            ("CLAUDE-OPUS-5-5", "claude-opus-5-5"), ("Claude-Opus-5-5[1m]", "claude-opus-5-5"), ("claude-opus-5-5", "Claude-Opus-5-5"),
        ):
            with self.subTest(key=key, model=model):
                self.assertEqual(self.model_window(key, model), 200_000)

    # A deliberate difference from the engine (the owner's #168 rule: [1m]/[2m] come out anywhere in a key). The engine
    # strips [1m] only at the end of a key and its family lookup sees an inner one (-5.md section 2): it gives
    # claude-opus-5-[1m]5 to Opus 5 and finds no family in claude-sonnet-[1m]5.5. The bar reads them as
    # claude-opus-5-5 and claude-sonnet-5.5, so the first applies to Opus 5.5 and not Opus 5, the second to Sonnet 5.
    def test_an_inner_1m_in_a_key_comes_out_where_the_engine_keeps_it(self):
        self.assertEqual(self.model_window("claude-opus-5-[1m]5", "claude-opus-5-5"), 200_000)
        self.assertEqual(self.model_window("claude-opus-5-[1m]5", "claude-opus-5"), 1_000_000)
        self.assertEqual(self.model_window("claude-sonnet-[1m]5.5", "claude-sonnet-5"), 200_000)

    # Non-ASCII digits (Arabic-Indic here), traced through the engine in -5.md section 4: its dot rewrite and its date
    # check read ASCII digits only, but its substring fallback (path B) then reaches what the bar's Unicode \d gives
    # directly, so the bar keeps \d in the dot rewrite and the date drop on purpose.
    def test_a_dot_between_non_ascii_digits_gives_the_engines_outcome_through_its_fallback(self):
        # no family in the key or the model, the exact match fails, the dot is not rewritten by the engine: no entry
        self.assertEqual(self.model_window("claude-opus-٥.5", "claude-opus-٥"), 1_000_000)
        # the engine finds claude-opus-5 in both: an entry
        self.assertEqual(self.model_window("claude-opus-5.٥", "claude-opus-5-٥"), 200_000)

    def test_a_model_entry_applies_when_its_key_continues_the_running_model_without_a_digit(self):
        for key in (
            "claude-opus-5-5-20251101", "claude-opus-5-5-20991231", "claude-opus-5-5-2099123", "claude-opus-5-5-209912311",
            "claude-opus-5-5-２０９９１２３１", "claude-opus-5-5-foo", "my-claude-opus-5-5",
        ):
            with self.subTest(key=key):
                self.assertEqual(self.model_window(key), 200_000)

    def test_a_dated_running_model_still_finds_the_undated_entry(self):
        self.assertEqual(self.model_window("claude-opus-5-5", "claude-opus-5-5-20251101"), 200_000)
        self.assertEqual(self.model_window("claude-opus-5-5-20991231", "claude-opus-5-5-20251101[1m]"), 200_000)

    def test_a_trailing_date_of_non_ascii_digits_gives_the_engines_outcome_through_its_fallback(self):
        # the engine's trailer check fails on the eight Arabic-Indic digits, then path B finds claude-opus-5-5: an entry
        self.assertEqual(self.model_window("claude-opus-5-5", "claude-opus-5-5-٢٠٢٥١١٠١"), 200_000)

    def test_a_model_entry_does_not_apply_to_another_model_or_a_digit_after_the_id(self):
        for key in ("claude-opus-4-5", "claude-opus-5", "claude-opus-5-50", "sonnet", "opus"):
            with self.subTest(key=key):
                self.assertEqual(self.model_window(key), 1_000_000)

    # Engine 2.1.336, agent-wiki notes/claude-code/2026-12-04-auto-compact-window-parsing-3.md, section 1: a key that
    # adds a version segment to the running id is another model. (The engine does apply the junk keys
    # claude-opus-5-5-1 and claude-opus-5-5-0, which the bar does not: a known limit.)
    def test_a_key_that_adds_a_version_segment_to_the_running_id_is_another_model(self):
        for key, model in (
            ("claude-opus-4-1", "claude-opus-4"), ("claude-sonnet-4-5", "claude-sonnet-4"),
            ("claude-sonnet-5-5", "claude-sonnet-5"), ("claude-opus-5-5", "claude-opus-5"), ("claude-opus-5-5[1m]", "claude-opus-5"),
            ("claude-opus-5-12", "claude-opus-5"),
        ):
            with self.subTest(key=key, model=model):
                self.assertEqual(self.model_window(key, model), 1_000_000)

    def test_a_date_or_other_tail_after_the_running_id_is_not_a_version_segment(self):
        for key, model in (("claude-opus-4-20250514", "claude-opus-4"), ("claude-opus-5-5-20251101", "claude-opus-5-5"), ("claude-opus-4-x", "claude-opus-4")):
            with self.subTest(key=key, model=model):
                self.assertEqual(self.model_window(key, model), 200_000)

    # Engine 2.1.336, agent-wiki notes/claude-code/2026-12-04-auto-compact-window-parsing-5.md, sections 1 and 4: the
    # engine rewrites a dot right after the major to a hyphen in the running model and in every key, before it matches
    # (claude-sonnet-5.5 is claude-sonnet-5-5, a different model from claude-sonnet-5).
    def test_a_dot_after_the_major_makes_a_key_another_model(self):
        for key, model in (
            ("claude-sonnet-5.5", "claude-sonnet-5"), ("claude-sonnet-5.1", "claude-sonnet-5"),
            ("claude-sonnet-5.5[1m]", "claude-sonnet-5"), ("claude-sonnet-5-5.5", "claude-sonnet-5"),
        ):
            with self.subTest(key=key, model=model):
                self.assertEqual(self.model_window(key, model), 1_000_000)

    def test_a_dot_after_the_major_is_a_hyphen_in_the_key_and_in_the_running_model(self):
        for key, model in (
            ("claude-opus-5.5", "claude-opus-5-5"), ("claude-opus-5-5", "claude-opus-5.5"),
            ("claude-sonnet-5.5", "claude-sonnet-5-5"), ("claude-sonnet-5-5", "claude-sonnet-5.5"),
            ("claude-opus-5.5[1m]", "claude-opus-5-5"), ("claude-opus-5.5-20251101", "claude-opus-5.5"),
        ):
            with self.subTest(key=key, model=model):
                self.assertEqual(self.model_window(key, model), 200_000)

    # The engine runs the dot rewrite with [1m] still in the string and strips it only afterwards (-5.md section 4), so a
    # [1m] between the major and the dot leaves the dot alone: the key is claude-sonnet-5.5, which still holds
    # claude-sonnet-5 (a dot after the minor is only a tail), not the other model claude-sonnet-5-5.
    def test_a_1m_between_the_major_and_the_dot_keeps_the_dot_a_tail(self):
        for key in ("claude-sonnet-5[1m].5", "claude-sonnet-5.[1m]5", "claude-sonnet-5[1M].5"):
            with self.subTest(key=key):
                self.assertEqual(self.model_window(key, "claude-sonnet-5"), 200_000)
        self.assertEqual(self.model_window("claude-sonnet-5-5", "claude-sonnet-5"), 1_000_000)

    # Same notes, sections 2 and 3: a dot after the minor, `_`, `-x`, `-latest`, a bare letter or a left prefix of any
    # length is only a tail or a prefix, so the key applies (the engine finds the id inside it).
    def test_other_tails_and_any_left_prefix_do_not_make_a_key_another_model(self):
        for key in (
            "claude-opus-5-5.1", "claude-opus-5-5.1[1m]", "claude-opus-5-5_5", "claude-opus-5-5-x", "claude-opus-5-5-latest",
            "claude-opus-5-5x", "claude-opus-5-5-v2", "claude-opus-5-5@20251101", "xclaude-opus-5-5", "x-claude-opus-5-5",
            "anthropic/claude-opus-5-5",
        ):
            with self.subTest(key=key):
                self.assertEqual(self.model_window(key), 200_000)

    # Section 2: the key already in canonical form beats a variant spelling, in either file order, even one spelled like
    # the running model.
    def test_the_canonical_key_beats_a_variant_in_either_file_order(self):
        variant, plain = {"autoCompactWindow": 200_000}, {"autoCompactWindow": 300_000}
        for entries in ({"claude-opus-5-5[1m]": variant, "claude-opus-5-5": plain}, {"claude-opus-5-5": plain, "claude-opus-5-5[1m]": variant}):
            with self.subTest(first=next(iter(entries))):
                self.assertEqual(statusbar.compact_window("claude-opus-5-5[1m]", 1_000_000, {}, [{"modelSettings": entries}]), 300_000)
        others = {"my-claude-opus-5-5": {"autoCompactWindow": 150_000}, "claude-opus-5-5-20251101": {"autoCompactWindow": 250_000}}
        self.assertEqual(self.model_window("claude-opus-5-5", others=others), 200_000)
        self.assertEqual(self.model_window("claude-opus-5-5", "claude-opus-5-5-20251101", others=others), 200_000)

    # Section 3: among variants the first in file order wins, whatever the running spelling.
    def test_the_first_variant_in_file_order_wins_and_the_running_spelling_gets_no_preference(self):
        mine, dated = {"autoCompactWindow": 150_000}, {"autoCompactWindow": 250_000}
        for entries, expected in (
            ({"my-claude-opus-5-5": mine, "Claude-Opus-5-5-20251101": dated}, 150_000),
            ({"Claude-Opus-5-5-20251101": dated, "my-claude-opus-5-5": mine}, 250_000),
        ):
            with self.subTest(first=next(iter(entries))):
                self.assertEqual(statusbar.compact_window("claude-opus-5-5-20251101", 1_000_000, {}, [{"modelSettings": entries}]), expected)

    # Engine 2.1.336 (mPn read, then observed in agent-wiki notes/claude-code/2026-12-04-auto-compact-window-parsing-4.md):
    # each file picks its own winner for the model, then a later file overrides an earlier one whatever the spelling.
    def test_a_later_file_overrides_an_earlier_one_whatever_the_key_spelling(self):
        for earlier, later, expected in (
            ("claude-opus-5-5", "claude-opus-5-5[1m]", 200_000),
            ("my-claude-opus-5-5", "claude-opus-5-5-20251101", 250_000),
        ):
            with self.subTest(earlier=earlier, later=later):
                files = [{"modelSettings": {earlier: {"autoCompactWindow": 400_000 if expected == 200_000 else 150_000}}},
                         {"modelSettings": {later: {"autoCompactWindow": expected}}}]
                self.assertEqual(statusbar.compact_window("claude-opus-5-5", 1_000_000, {}, files), expected)

    def test_a_file_without_an_entry_for_the_model_leaves_an_earlier_files_entry(self):
        files = [{"modelSettings": {"claude-opus-5-5[1m]": {"autoCompactWindow": 200_000}}}, {"modelSettings": {"claude-sonnet-5-5": {"autoCompactWindow": 150_000}}}]
        self.assertEqual(statusbar.compact_window("claude-opus-5-5", 1_000_000, {}, files), 200_000)

    def test_an_empty_model_id_matches_only_an_empty_key(self):
        self.assertEqual(self.model_window("claude-opus-5-5", ""), 1_000_000)
        self.assertEqual(self.model_window("", ""), 200_000)
        self.assertEqual(self.model_window("[1m]", ""), 200_000)

    def test_env_wins_and_is_capped_at_the_model_window(self):
        self.assertEqual(statusbar.compact_window("m", 200_000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "150000"}, [{"autoCompactWindow": 300_000}]), 150_000)
        self.assertEqual(statusbar.compact_window("m", 200_000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "500000"}, []), 200_000)

    def test_later_file_wins_and_a_top_level_value_resets_per_model(self):
        files = [{"modelSettings": {"m": {"autoCompactWindow": 150_000}}}, {"autoCompactWindow": 300_000}]
        self.assertEqual(statusbar.compact_window("m", 1_000_000, {}, files), 300_000)
        files = [{"autoCompactWindow": 300_000}, {"modelSettings": {"m": {"autoCompactWindow": 150_000}}}]
        self.assertEqual(statusbar.compact_window("m", 1_000_000, {}, files), 150_000)

    def test_auto_and_nothing_mean_the_model_window(self):
        self.assertEqual(statusbar.compact_window("m", 200_000, {}, [{"modelSettings": {"m": {"autoCompactWindow": "auto"}}}]), 200_000)
        self.assertEqual(statusbar.compact_window("m", 200_000, {}, []), 200_000)

    # Engine 2.1.336 (probe of 2026-12-04, agent-wiki notes/claude-code/2026-12-04-auto-compact-window-parsing.md).
    def window_from_files(self, *files):
        return statusbar.compact_window("m", 1_000_000, {}, list(files))

    def test_a_settings_file_keeps_only_an_integer_of_100k_or_more(self):
        self.assertEqual(self.window_from_files({"autoCompactWindow": 350_000}), 350_000)
        self.assertEqual(self.window_from_files({"autoCompactWindow": 150_000}), 150_000)
        self.assertEqual(self.window_from_files({"autoCompactWindow": 100_000}), 100_000)

    def test_a_top_level_string_or_small_integer_is_dropped_so_the_earlier_file_stands(self):
        earlier = {"autoCompactWindow": 300_000}
        for dropped in ("400k", "0.4M", "400000", "auto", 400, 99_999, 0, True, None):
            with self.subTest(dropped=dropped):
                self.assertEqual(self.window_from_files(earlier, {"autoCompactWindow": dropped}), 300_000)

    def test_a_dropped_top_level_value_leaves_the_model_window_alone(self):
        files = [{"modelSettings": {"m": {"autoCompactWindow": 150_000}}}, {"autoCompactWindow": "auto"}]
        self.assertEqual(self.window_from_files(*files), 150_000)

    def test_a_dropped_top_level_value_alone_means_the_model_window(self):
        for dropped in ("400k", "auto", 400):
            with self.subTest(dropped=dropped):
                self.assertEqual(self.window_from_files({"autoCompactWindow": dropped}), 1_000_000)

    def test_a_model_entry_takes_an_integer_of_100k_or_more(self):
        files = [{"autoCompactWindow": 300_000, "modelSettings": {"m": {"autoCompactWindow": 400_000}}}]
        self.assertEqual(self.window_from_files(*files), 400_000)

    def test_a_model_entry_of_auto_is_the_model_window(self):
        files = [{"autoCompactWindow": 300_000, "modelSettings": {"m": {"autoCompactWindow": "auto"}}}]
        self.assertEqual(self.window_from_files(*files), 1_000_000)

    def test_a_dropped_model_entry_falls_back_to_the_top_level_value(self):
        for dropped in ("400k", "0.4M", "400000", 400, 99_999):
            with self.subTest(dropped=dropped):
                files = [{"autoCompactWindow": 350_000, "modelSettings": {"m": {"autoCompactWindow": dropped}}}]
                self.assertEqual(self.window_from_files(*files), 350_000)

    def test_env_reads_k_and_m_suffixes(self):
        for text, tokens in (("400k", 400_000), ("0.4M", 400_000), ("400K", 400_000), ("1m", 1_000_000), ("150000", 150_000), ("1000000.0", 1_000_000)):
            with self.subTest(text=text):
                self.assertEqual(statusbar.compact_window("m", 1_000_000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": text}, []), tokens)

    def env_window(self, text):
        return statusbar.compact_window("m", 2_000_000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": text}, [{"autoCompactWindow": 300_000}])

    def test_env_reads_the_spellings_the_engine_reads(self):
        for text, tokens in (
            ("400_000", 400_000), ("400,000", 400_000), ("400 000", 400_000), ("400 000", 400_000), ("1,000,000", 1_000_000),
            ("+400000", 400_000), ("4e5", 400_000), ("1e6", 1_000_000), ("1.5e5", 150_000),
            ("400 k", 400_000), ("400K", 400_000), ("0.4M", 400_000), ("  400k  ", 400_000), ("100.0006k", 100_001),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.env_window(text), tokens)

    def test_env_reads_the_leading_digits_of_trailing_text_as_tokens(self):
        for text in ("400abc", "1,5"):
            with self.subTest(text=text):
                self.assertEqual(self.env_window(text), 100_000)

    def test_env_that_is_below_one_token_is_ignored(self):
        for text in ("0.5", "auto", "", "-400000", "1e999k"):
            with self.subTest(text=text):
                self.assertEqual(self.env_window(text), 300_000)

    # Engine 2.1.336, agent-wiki notes/claude-code/2026-12-04-auto-compact-window-parsing.md, last follow-up: an exponent
    # form whose value is not an integer is unusable (not read as its leading integer), and the "at least 1" check runs
    # on the unrounded number. 1e-1 follows the same code path (read, not probed).
    def test_env_with_a_non_integer_exponent_value_is_ignored(self):
        for text in ("1.5e0", "4.00005e4", "1e-1"):
            with self.subTest(text=text):
                self.assertEqual(self.env_window(text), 300_000)

    def test_env_suffixed_value_below_one_token_before_rounding_is_ignored(self):
        for text in ("0.0007k", "0.0004k"):
            with self.subTest(text=text):
                self.assertEqual(self.env_window(text), 300_000)
        self.assertEqual(self.env_window("0.001k"), 100_000)  # exactly 1 token: usable, raised to the 100,000 minimum

    def test_a_settings_integer_above_the_safe_integer_limit_is_dropped(self):
        self.assertEqual(self.window_from_files({"autoCompactWindow": 300_000}, {"autoCompactWindow": 9_007_199_254_740_991}), 1_000_000)
        self.assertEqual(self.window_from_files({"autoCompactWindow": 300_000}, {"autoCompactWindow": 9_007_199_254_740_993}), 300_000)
        self.assertEqual(self.window_from_files({"autoCompactWindow": 300_000}, {"autoCompactWindow": 1e20}), 300_000)
        files = [{"autoCompactWindow": 300_000, "modelSettings": {"m": {"autoCompactWindow": 9_007_199_254_740_993}}}]
        self.assertEqual(self.window_from_files(*files), 300_000)

    def test_env_bare_number_is_tokens_clamped_to_100k(self):
        for text in ("400", "99999", "1000"):
            with self.subTest(text=text):
                self.assertEqual(statusbar.compact_window("m", 1_000_000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": text}, [{"autoCompactWindow": 300_000}]), 100_000)

    def test_env_that_is_unusable_falls_through_to_the_settings(self):
        for text in ("abc", "0"):
            with self.subTest(text=text):
                self.assertEqual(statusbar.compact_window("m", 1_000_000, {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": text}, [{"autoCompactWindow": 300_000}]), 300_000)

    def test_ceiling_is_33k_below_the_window(self):
        self.assertEqual(statusbar.ceiling(300_000), 267_000)

    def test_settings_files_order_on_windows(self):
        paths = statusbar.settings_files("C:/u", "C:/p", "win32")
        self.assertEqual([p.replace("\\", "/") for p in paths], ["C:/u/.claude/settings.json", "C:/p/.claude/settings.json", "C:/p/.claude/settings.local.json", "C:/ProgramData/ClaudeCode/managed-settings.json"])


class BranchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, rel, text):
        p = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def test_branch_from_a_subdirectory(self):
        self.write("repo/.git/HEAD", "ref: refs/heads/feature/x\n")
        os.makedirs(os.path.join(self.tmp, "repo/src"))
        self.assertEqual(statusbar.branch(os.path.join(self.tmp, "repo/src")), "feature/x")

    def test_branch_in_a_linked_worktree(self):
        self.write("main/.git/worktrees/wt/HEAD", "ref: refs/heads/wt-branch\n")
        self.write("wt/.git", "gitdir: " + os.path.join(self.tmp, "main/.git/worktrees/wt") + "\n")
        self.assertEqual(statusbar.branch(os.path.join(self.tmp, "wt")), "wt-branch")

    def test_detached_head_shows_short_sha(self):
        self.write("repo/.git/HEAD", "0123456789abcdef0123456789abcdef01234567\n")
        self.assertEqual(statusbar.branch(os.path.join(self.tmp, "repo")), "0123456")

    def test_no_repo(self):
        # The walk stops at the temp dir, so a .git above it (a dotfiles repo in the home folder) cannot leak in.
        self.assertIsNone(statusbar.branch(self.tmp, stop_dir=self.tmp))

    def test_walk_stops_at_stop_dir(self):
        self.write("repo/.git/HEAD", "ref: refs/heads/main\n")
        os.makedirs(os.path.join(self.tmp, "repo/src"))
        self.assertIsNone(statusbar.branch(os.path.join(self.tmp, "repo/src"), stop_dir=os.path.join(self.tmp, "repo/src")))


class OriginRemoteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def write(self, rel, text):
        p = os.path.join(self.tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def remote(self, url, rel="repo"):
        self.write(rel + "/.git/config", "[core]\n\tbare = false\n[remote \"upstream\"]\n\turl = https://x.org/no/pe\n"
                   "[remote \"origin\"]\n\turl = " + url + "\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n")
        return statusbar.origin_remote(os.path.join(self.tmp, rel))

    def test_gitlab_with_subgroups(self):
        self.assertEqual(self.remote("https://gitlab.com/grp/sub/proj.git"), ("gitlab", "grp/sub/proj"))

    def test_github_scp_style(self):
        self.assertEqual(self.remote("git@github.com:Doofess/claude-setup.git"), ("github", "Doofess/claude-setup"))

    def test_self_hosted_gitlab(self):
        self.assertEqual(self.remote("https://gitlab.example.org/a/b"), ("gitlab", "a/b"))

    def test_ssh_url_with_port(self):
        self.assertEqual(self.remote("ssh://git@gitlab.example.org:2222/a/b.git"), ("gitlab", "a/b"))

    def test_other_host(self):
        self.assertEqual(self.remote("https://bitbucket.org/a/b"), ("other", "a/b"))

    def test_linked_worktree_resolves_through_commondir(self):
        self.remote("https://gitlab.com/a/b.git", "main")
        self.write("main/.git/worktrees/wt/commondir", "../..\n")
        self.write("wt/.git", "gitdir: " + os.path.join(self.tmp, "main/.git/worktrees/wt") + "\n")
        os.makedirs(os.path.join(self.tmp, "wt/src"))
        self.assertEqual(statusbar.origin_remote(os.path.join(self.tmp, "wt/src")), ("gitlab", "a/b"))

    def test_no_repo(self):
        os.makedirs(os.path.join(self.tmp, "empty"))
        self.assertIsNone(statusbar.origin_remote(os.path.join(self.tmp, "empty/none"), stop_dir=os.path.join(self.tmp, "empty")))

    def test_repo_without_origin(self):
        self.write("repo/.git/config", "[core]\n\tbare = false\n")
        self.assertIsNone(statusbar.origin_remote(os.path.join(self.tmp, "repo")))

    def test_gitlab_repo_renders_with_gitlab_icon_and_orange(self):
        self.remote("https://gitlab.com/grp/proj.git")
        data = {"workspace": {"current_dir": os.path.join(self.tmp, "repo")}}
        raw = statusbar.fit(statusbar.segments(data, {}, 0, [], None), 200)
        orange = "38;2;252;109;38"
        self.assertIn(statusbar.sgr(orange, "\uf296 "), raw)
        self.assertIn(statusbar.sgr(orange, "grp/proj"), raw)
        self.assertEqual([span["colour"] for span in statusbar.spans(raw) if "grp/proj" in span["text"]], ["#fc6d26"])

    def test_workspace_repo_with_a_gitlab_origin_takes_the_gitlab_look(self):
        self.remote("https://gitlab.com/grp/proj.git")
        data = {"workspace": {"current_dir": os.path.join(self.tmp, "repo"), "repo": "me/other"}}
        raw = statusbar.fit(statusbar.segments(data, {}, 0, [], None), 200)
        self.assertIn(statusbar.sgr("38;2;252;109;38", "me/other"), raw)

    def test_labels_keep_the_bare_name(self):
        self.remote("https://gitlab.com/grp/proj.git")
        data = {"workspace": {"current_dir": os.path.join(self.tmp, "repo")}}
        self.assertTrue(statusbar.plain(statusbar.fit(statusbar.segments(data, {}, 0, [], None, icons=False), 200)).startswith("grp/proj "))


class RowTest(unittest.TestCase):
    NOW = 1_700_000_000
    MARKERS = {  # what to look for in the plain row, in the order the pieces should disappear when the terminal narrows
        "session time": "1h33m", "cost": "$ 1.23", "7d reset": "→ 3d4h", "5h reset": "→ 2h10m",
        "7d meter": "41%", "5h meter": "23%",
    }

    def demo_row(self, icons=True, **changes):
        data = json.loads(json.dumps(statusbar.DEMO))
        for k, v in changes.items():
            data[k] = v
        return statusbar.segments(data, {}, self.NOW, [{"autoCompactWindow": 300_000}], "main", icons=icons)

    def test_one_row_places_everything(self):
        row = statusbar.plain(statusbar.fit(self.demo_row(), 200))
        # Each icon takes a cell and a space (plain() shows the icon as a space): the non-Mono Nerd Font
        # variants draw glyphs wider than one cell, and without the space they overlap the text.
        self.assertEqual(row, "  Doofess/claude-setup    main │   Opus   high │   ████████ 42%  112k/267k │   5H ████████ 23%  → 2h10m │   7D ████████ 41%  → 3d4h │ $ 1.23 │   1h33m")

    def test_labels_instead_of_icons(self):
        # --labels: dim words for fonts without the Nerd Font glyphs; the rest of the line is the same.
        row = statusbar.plain(statusbar.fit(self.demo_row(icons=False), 200))
        self.assertEqual(row, "Doofess/claude-setup  main │ Opus · high │ ctx ████████ 42%  112k/267k │ 5H ████████ 23%  → 2h10m │ 7D ████████ 41%  → 3d4h │ $ 1.23 │ session 1h33m")

    def test_window_meters_name_their_window(self):
        # The 5-hour and 7-day meters say which window they are, in the bar's level colour, beside the icon.
        row = statusbar.fit(self.demo_row(), 200)
        fill = statusbar.level_colours(23)[0]
        self.assertIn(statusbar.sgr(fill, "5H") + " " + statusbar.meter(23, 8), row)
        self.assertIn(statusbar.sgr(statusbar.level_colours(41)[0], "7D") + " " + statusbar.meter(41, 8), row)
        self.assertEqual(statusbar.plain(row).count("5H"), 1)  # the word once, in icon mode as in --labels

    def test_refills_leftover_space_with_smaller_pieces(self):
        # At 122 cells the 7-day reset drops before the 5-hour one, but once the 5-hour reset (one cell wider)
        # has gone too, the 7-day reset fits again and comes back: the line uses the width rather than leaving a gap.
        row = statusbar.plain(statusbar.fit(self.demo_row(), 122))
        self.assertEqual(len(row), 122)
        self.assertNotIn("$ 1.23", row)
        self.assertNotIn("→ 2h10m", row)
        for marker in ("Doofess/claude-setup", "high", "→ 3d4h"):
            self.assertIn(marker, row)

    def test_short_repo(self):
        self.assertEqual(statusbar.short_repo("Doofess/claude-setup", 20), "Doofess/claude-setup")
        self.assertEqual(statusbar.short_repo("Doofess/claude-setup", 19), "claude-setup")
        self.assertEqual(statusbar.short_repo("Doofess/claude-setup", 9), "claude-s…")
        self.assertEqual(statusbar.short_repo("Doofess/claude-setup", 0), "c…")

    def test_layout_lists_the_dropped_pieces_in_display_order(self):
        line, dropped = statusbar.layout(self.demo_row(), 120)
        self.assertEqual(line, statusbar.fit(self.demo_row(), 120))
        self.assertEqual([statusbar.plain(t).strip() for t, *_ in dropped], ["→ 2h10m", "→ 3d4h", "$ 1.23", "1h33m"])
        self.assertEqual(statusbar.layout(self.demo_row(), 200)[1], [])

    def test_overflow_record(self):
        segs = self.demo_row()
        _, dropped = statusbar.layout(segs, 120)
        record = statusbar.overflow_record([s for s in segs if s not in dropped], dropped, 110, self.NOW, 0)
        self.assertEqual(record["columns"], 110)
        self.assertEqual(record["written_at"], self.NOW)
        self.assertEqual(len(record["pieces"]), 4)
        self.assertEqual(record["pieces"][2], [{"text": "$ ", "colour": "green", "bold": False}, {"text": "1.23", "colour": "#ffffff", "bold": False}])

    def width_where(self, test):
        """The widest line width whose dropped pieces pass test (a predicate on their plain texts)."""
        for width in range(200, 60, -1):
            _, dropped = statusbar.layout(self.demo_row(), width)
            if test([statusbar.plain(s.text).strip() for s in dropped]):
                return width
        self.fail("no such width")

    def record_at(self, width):
        segs = statusbar.layout(self.demo_row(), width)
        kept = [s for s in self.demo_row() if s not in segs[1]]
        return statusbar.overflow_record(kept, segs[1], width + statusbar.MARGIN, self.NOW, 0), segs[0]

    @staticmethod
    def text(entry):
        return "".join(span["text"] for span in entry["spans"])

    def test_reset_under_its_meter(self):
        width = self.width_where(lambda d: "→ 3d4h" in d and not any("41%" in p for p in d))
        record, line = self.record_at(width)
        row = statusbar.plain(line)
        seven = [e for e in record["under"] if self.text(e) == "3d4h"]
        self.assertEqual(len(seven), 1, record["under"])
        self.assertEqual(seven[0]["col"], statusbar.STATUS_X + row.index(statusbar.BLOCK, row.index("7D")))
        self.assertEqual(seven[0]["rank"], statusbar.P_7D_RESET)  # a reset time competes by its drop priority too

    def test_meter_and_reset_move_together(self):
        width = self.width_where(lambda d: any("41%" in p for p in d))
        record, _ = self.record_at(width)
        self.assertEqual([statusbar.plain(self.text(e)).strip() for e in record["bars"]], ["7D ████████ 41%  → 3d4h"])
        for entry in record["under"] + record["right"]:
            self.assertNotIn("3d4h", self.text(entry))
            self.assertNotIn("41%", self.text(entry))
        self.assertEqual(record["bars"][0]["rank"], statusbar.P_7D)

    def test_moved_bar_lines_up_under_the_last_top_bar(self):
        width = self.width_where(lambda d: any("41%" in p for p in d))
        record, line = self.record_at(width)
        row = statusbar.plain(line)
        bar = statusbar.plain(self.text(record["bars"][0]))
        self.assertEqual(record["bars"][0]["col"] + bar.index(statusbar.BLOCK), statusbar.STATUS_X + row.index(statusbar.BLOCK, row.index("5H")))

        width = self.width_where(lambda d: any("23%" in p for p in d))
        record, line = self.record_at(width)
        row = statusbar.plain(line)
        first, second = record["bars"]
        self.assertIn("5H", self.text(first))
        self.assertIn("7D", self.text(second))
        self.assertEqual(first["col"] + statusbar.plain(self.text(first)).index(statusbar.BLOCK), statusbar.STATUS_X + row.index(statusbar.BLOCK))
        self.assertEqual(second["col"], first["col"] + statusbar.cells(self.text(first)) + 3)

    def test_moved_bar_clears_the_reset_under_the_last_top_bar(self):
        # With 7D moved and the 5H reset under the 5H bar, both would start under 5H's first block: the bar
        # gives way and starts a separator after the reset time.
        width = self.width_where(lambda d: "→ 2h10m" in d and any("41%" in p for p in d))
        record, _ = self.record_at(width)
        (reset,) = record["under"]
        self.assertEqual(self.text(reset), "2h10m")
        self.assertEqual(record["bars"][0]["col"], reset["col"] + statusbar.cells(self.text(reset)) + 3)

    def test_put_back_never_keeps_a_reset_without_its_meter(self):
        S = statusbar.Segment
        row = [S("A" * 10, 0, 0, ""), S("M" * 30, 2, 1, "meter:7d"), S("RRR", 4, 1, "reset:7d")]
        line, dropped = statusbar.layout(row, 20)
        self.assertEqual(line, "A" * 10)
        self.assertEqual([s.text for s in dropped], ["M" * 30, "RRR"])

    def test_right_pieces_carry_rank(self):
        record, _ = self.record_at(self.width_where(lambda d: "$ 1.23" in d and "1h33m" in d))
        ranks = {statusbar.plain(self.text(e)).strip(): e["rank"] for e in record["right"]}
        self.assertGreater(ranks["1h33m"], ranks["$ 1.23"])

    def test_pieces_stay_the_flat_list(self):
        segs = self.demo_row()
        line, dropped = statusbar.layout(segs, 116)
        kept = [s for s in segs if s not in dropped]
        record = statusbar.overflow_record(kept, dropped, 120, self.NOW, 27)
        self.assertEqual(record["pieces"], [statusbar.spans(s.text) for s in dropped])
        self.assertEqual(record["label"], 27)

    def test_mode_label_from_transcript(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)

        def transcript(name, *lines):
            path = os.path.join(folder, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            return path

        def mode(m):
            return json.dumps({"type": "permission-mode", "permissionMode": m, "sessionId": "x"})

        filler = "\n".join(json.dumps({"type": "user", "message": "x" * 200}) for _ in range(24_000))  # about 5 MB
        self.assertEqual(statusbar.mode_label_cells(transcript("plan.jsonl", mode("default"), mode("plan"))), statusbar.LABEL_CELLS["plan"])
        self.assertEqual(statusbar.mode_label_cells(transcript("default.jsonl", mode("plan"), mode("default"))), 0)
        self.assertEqual(statusbar.mode_label_cells(os.path.join(folder, "missing.jsonl")), statusbar.LABEL_CELLS["bypassPermissions"])
        self.assertEqual(statusbar.mode_label_cells(None), statusbar.LABEL_CELLS["bypassPermissions"])
        self.assertEqual(statusbar.mode_label_cells(transcript("odd.jsonl", mode("someNewMode"))), statusbar.LABEL_CELLS["bypassPermissions"])
        big = transcript("big.jsonl", mode("default"), filler, mode("plan"), filler[:9_000].rsplit("\n", 1)[0])
        self.assertGreater(os.path.getsize(big), 5_000_000)
        self.assertEqual(statusbar.mode_label_cells(big), statusbar.LABEL_CELLS["plan"])
        # Only the tail is read: a mode line 5 MB back is not found, and the bypass width stands.
        self.assertEqual(statusbar.mode_label_cells(transcript("old.jsonl", mode("plan"), filler)), statusbar.LABEL_CELLS["bypassPermissions"])

    def test_mode_label_keeps_the_last_known_width_through_a_long_turn(self):
        # A big turn writes more than LABEL_TAIL between two permission-mode entries: the tail has none, and the
        # width the session's last overflow record said stands instead of the bypass guess.
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "t.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "permission-mode", "permissionMode": "plan"}) + "\n" + "x" * (statusbar.LABEL_TAIL + 10) + "\n")
        self.assertEqual(statusbar.mode_label_cells(path, statusbar.LABEL_CELLS["plan"]), statusbar.LABEL_CELLS["plan"])
        self.assertEqual(statusbar.mode_label_cells(path), statusbar.LABEL_CELLS["bypassPermissions"])
        self.assertEqual(statusbar.mode_label_cells(None, 0), 0)
        # An entry in the tail wins over the last record's width.
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "permission-mode", "permissionMode": "acceptEdits"}) + "\n")
        self.assertEqual(statusbar.mode_label_cells(path, statusbar.LABEL_CELLS["plan"]), statusbar.LABEL_CELLS["acceptEdits"])

    def test_last_label_reads_the_session_record(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        self.assertIsNone(statusbar.last_label(home, "s1"))
        statusbar.write_overflow(home, "s1", {"written_at": time.time(), "columns": 120, "pieces": [], "label": 17})
        self.assertEqual(statusbar.last_label(home, "s1"), 17)
        statusbar.write_overflow(home, "s2", {"written_at": time.time(), "columns": 120, "pieces": []})  # an older bar's record
        self.assertIsNone(statusbar.last_label(home, "s2"))

    def test_no_pr_number_on_the_bar(self):
        # Claude Code draws its own PR badge next to the status line, so the bar leaves it out.
        self.assertNotIn("#12", statusbar.plain(statusbar.fit(self.demo_row(pr={"number": 12}), 200)))

    def test_model_and_effort_stay_together(self):
        # At 110 cells the effort used to move to the overflow alone; now it stays beside the model.
        line, dropped = statusbar.layout(self.demo_row(), 110)
        row = statusbar.plain(line)
        self.assertIn("Opus", row)
        self.assertIn("high", row)
        self.assertNotIn("high", [statusbar.plain(t).strip() for t, *_ in dropped])

    def test_session_time_and_its_clock_are_the_repo_violet(self):
        raw = statusbar.fit(self.demo_row(), 200)
        self.assertTrue(raw.endswith(statusbar.sgr(statusbar.VIOLET, statusbar.ICONS["time"] + " ") + statusbar.sgr(statusbar.VIOLET, "1h33m")), repr(raw[-60:]))
        self.assertNotEqual(statusbar.ICONS["time"], statusbar.ICONS["5h"])  # its own clock, not the 5-hour window's
        self.assertNotIn("1h33m", statusbar.plain(statusbar.fit(self.demo_row(cost={"total_cost_usd": 1.23}), 200)))

    def test_fmt_elapsed(self):
        for ms, text in [(0, "0m"), (59_000, "0m"), (12 * 60_000, "12m"), (5_580_000, "1h33m"), (26 * 3_600_000 + 60_000, "1d2h"), (24 * 3_600_000 + 60_000, "1d")]:
            self.assertEqual(statusbar.fmt_elapsed(ms), text, ms)

    def test_a_duration_that_is_not_a_time_is_left_out(self):
        # The line must survive it: int() of infinity or NaN raises, and a negative time means nothing.
        for ms in [float("inf"), float("nan"), -1, True]:
            row = statusbar.plain(statusbar.fit(self.demo_row(cost={"total_cost_usd": 1.23, "total_duration_ms": ms}), 200))
            self.assertIn("$ 1.23", row, ms)
            self.assertFalse(row.rstrip().endswith("m") or row.rstrip().endswith("h"), (ms, row[-20:]))

    def test_lines_changed_are_not_shown(self):
        self.assertNotIn("+156", statusbar.plain(statusbar.fit(self.demo_row(), 200)))

    def test_pieces_drop_by_importance(self):
        gone_at = {}
        for width in range(200, 10, -1):
            row = statusbar.plain(statusbar.fit(self.demo_row(), width))
            for name, marker in self.MARKERS.items():
                if marker not in row:
                    gone_at.setdefault(name, width)
            for marker in ("Doofess/claude-setup", "main", "Opus", "42%", "112k/267k"):
                self.assertIn(marker, row, f"{marker} dropped at width {width}")
            self.assertTrue(row.lstrip(" " + statusbar.ICONS["repo"]).startswith("Doofess/claude-setup"), f"repo not first at width {width}")
        self.assertEqual(list(gone_at), list(self.MARKERS))
        self.assertGreater(len(set(gone_at.values())), 1)

    def test_fits_a_120_column_terminal_with_repo(self):
        row = statusbar.plain(statusbar.fit(self.demo_row(), 116))
        self.assertLessEqual(len(row), 116)
        self.assertIn("Doofess/claude-setup", row)

    def test_absent_data(self):
        row = self.demo_row(rate_limits={}, effort=None, cost=None, context_window={"total_input_tokens": 0, "context_window_size": 300_000})
        self.assertEqual(statusbar.plain(statusbar.fit(row, 200)), "  Doofess/claude-setup    main │   Opus │   ████████ 0%  0/267k")

    def test_cost_model_and_effort_are_coloured(self):
        raw = statusbar.fit(self.demo_row(), 200)
        # The dollar sign is the cost's icon, green with a space after it; the amount is white.
        self.assertIn(statusbar.sgr(statusbar.GREEN, "$ ") + statusbar.sgr(statusbar.WHITE, "1.23"), raw)
        self.assertIn("\x1b[1m\x1b[38;2;215;119;87mOpus", raw)
        self.assertIn("\x1b[" + statusbar.ERROR_RED + "mhigh", raw)

    def test_repo_icon_is_violet_like_the_repo(self):
        workspace = dict(statusbar.DEMO["workspace"], current_dir=github_checkout(self))
        raw = statusbar.fit(self.demo_row(workspace=workspace), 200)
        self.assertIn(statusbar.sgr(statusbar.VIOLET, statusbar.ICONS["repo"] + " "), raw)

    def test_model_icon_takes_the_model_colour(self):
        raw = statusbar.fit(self.demo_row(), 200)
        self.assertIn(statusbar.sgr(statusbar.CLAUDE_ORANGE, statusbar.ICONS["model"] + " "), raw)
        raw = statusbar.fit(self.demo_row(model={"id": "x", "display_name": "Other"}), 200)
        self.assertIn(statusbar.sgr(statusbar.WHITE, statusbar.ICONS["model"] + " "), raw)  # unknown model: white

    def test_effort_has_a_bolt_in_its_colour(self):
        # A bolt before the effort instead of the dot; --labels keeps the dot.
        self.assertEqual(statusbar.ICONS["effort"], "")  # fa-flash, not U+26A1, which draws as a colour emoji
        raw = statusbar.fit(self.demo_row(), 200)
        self.assertIn(statusbar.sgr(statusbar.ERROR_RED, statusbar.ICONS["effort"] + " ") + statusbar.sgr(statusbar.ERROR_RED, "high"), raw)
        self.assertNotIn(" · ", statusbar.plain(raw))
        self.assertIn("Opus · high", statusbar.plain(statusbar.fit(self.demo_row(icons=False), 200)))

    def test_model_icon_is_an_agent(self):
        self.assertEqual(statusbar.ICONS["model"], "󰚩")  # md-robot

    def test_model_colours(self):
        for name, code in [("Opus", "38;2;215;119;87"), ("claude-sonnet-5-5", 94), ("Haiku", 36), ("Fable 5.1", "38;2;255;215;0"), ("Mythos", 92), ("Other", None)]:
            self.assertEqual(statusbar.model_colour(name), code, name)
        # every model its own colour, and no two of them the same hue (35 and 95 look alike in most schemes)
        codes = list(statusbar.MODEL_COLOURS.values())
        self.assertEqual(len(codes), len(set(codes)))
        self.assertEqual(len({hue_family(c) for c in codes}), len(codes))
        self.assertEqual(statusbar.spans(statusbar.sgr(statusbar.MODEL_COLOURS["opus"], "Opus"))[0]["colour"], "#d77757")

    def test_fable_is_a_gold_gradient(self):
        raw = statusbar.fit(self.demo_row(model={"id": "claude-fable-5-1", "display_name": "Fable 5.1"}), 200)
        self.assertIn(statusbar.sgr("38;2;255;215;0", statusbar.ICONS["model"] + " "), raw)
        self.assertIn("\x1b[38;2;255;215;0mF", raw)
        self.assertIn("\x1b[38;2;255;140;0m1", raw)
        self.assertEqual(statusbar.plain(raw).count("Fable 5.1"), 1)
        self.assertEqual(statusbar.spans(statusbar.model_text("Fable 5.1"))[0]["colour"], "#ffd700")
        self.assertTrue(all(span["bold"] for span in statusbar.spans(statusbar.model_text("Fable 5.1"))))

    def test_effort_colours(self):
        for level, code in [("low", 32), ("medium", 33), ("high", "38;2;255;107;128"), ("xhigh", "38;2;175;135;255"),
                            ("max", "38;2;235;95;87"), ("odd", None)]:
            self.assertEqual(statusbar.effort_colour(level), code, level)
        # every level its own colour, no two of them the same hue (31 and 91 look alike in most schemes); max is a
        # rainbow whose bolt is its red
        hues = [hue_family(c) for level, c in statusbar.EFFORT_COLOURS.items() if level != "max"]
        self.assertEqual(len(set(hues)), len(hues))

    def test_branch_icon_is_the_meters_yellow(self):
        raw = statusbar.fit(self.demo_row(), 200)
        self.assertIn(statusbar.sgr(statusbar.LEVELS["yellow"][0], statusbar.ICONS["branch"] + " ") + statusbar.sgr(statusbar.WHITE, "main"), raw)

    def test_xhigh_and_max_are_the_effort_pickers_still_frames(self):
        # The /effort picker shimmers xhigh (autoAccept violet, one letter lit #d0b4ff) and runs max through the
        # rainbow; the bar holds one frame of each: the light on xhigh's middle letter, max's rainbow going on from its bolt.
        looks = lambda level: [(span["text"], span["colour"]) for span in statusbar.spans(statusbar.effort_text(level))]
        self.assertEqual(looks("xhigh"), [("xh", "#af87ff"), ("i", "#d0b4ff"), ("gh", "#af87ff")])
        self.assertEqual(looks("max"), [("m", "#f58b57"), ("a", "#fac35f"), ("x", "#91c882")])
        self.assertEqual(looks("high"), [("high", "#ff6b80")])
        self.assertEqual(looks("odd"), [("odd", None)])
        raw = statusbar.fit(self.demo_row(effort={"level": "max"}), 200)
        self.assertIn(statusbar.sgr("38;2;235;95;87", statusbar.ICONS["effort"] + " "), raw)
        self.assertIn(statusbar.effort_text("max"), raw)

    def test_only_common_characters(self):
        # No private-use (Nerd Font) code points: the bar must read the same in Consolas or Cascadia Mono.
        row = statusbar.plain(statusbar.fit(self.demo_row(icons=False), 200))
        self.assertEqual([c for c in row if ord(c) > 0x2FFF], [])

    def test_meter_icon_and_text_take_the_level_colour(self):
        raw = statusbar.fit(self.demo_row(), 200)
        fill = statusbar.level_colours(42)[0]
        self.assertIn(statusbar.sgr(fill, statusbar.ICONS["ctx"] + " "), raw)
        self.assertIn(statusbar.sgr(fill, " 42%  112k/267k"), raw)
        raw = statusbar.fit(self.demo_row(icons=False), 200)
        self.assertIn(statusbar.sgr(fill, "ctx "), raw)

    def test_repo_is_violet_and_nothing_is_grey(self):
        raw = statusbar.fit(self.demo_row(), 200)
        self.assertIn(f"\x1b[{statusbar.VIOLET}mDoofess/claude-setup", raw)  # Claude Code's own highlight colour
        self.assertNotIn("\x1b[90m", raw)
        self.assertNotIn("\x1b[2m", raw)

    def test_everything_visible_has_an_explicit_colour(self):
        # The terminal's default foreground is a light grey in most schemes, so the chrome (icons, branch,
        # separators, reset times) is sent as exact white rather than left to the default.
        for icons in (True, False):
            for span in statusbar.spans(statusbar.fit(self.demo_row(icons=icons), 200)):
                if span["text"].strip():
                    self.assertIsNotNone(span["colour"], repr(span["text"]))
        raw = statusbar.fit(self.demo_row(), 200)
        self.assertIn(statusbar.sgr(statusbar.WHITE, "main"), raw)
        self.assertIn(statusbar.sgr(statusbar.WHITE, " │ "), raw)
        self.assertIn(statusbar.sgr(statusbar.WHITE, "→ 2h10m"), raw)

    def test_colours_are_the_sixteen_or_the_named_ones(self):
        # The terminal's 16, plus the repo's violet and the effort red (Claude Code's exact theme colours) and the meter levels (24-bit).
        text = statusbar.fit(self.demo_row(), 200)
        allowed = {"0", "1", "4", statusbar.VIOLET, statusbar.WHITE, statusbar.ERROR_RED, "38;2;215;119;87"} | {str(c) for c in range(30, 38)} | {str(c) for c in range(90, 98)}
        allowed |= {code for pair in statusbar.LEVELS.values() for code in pair}
        allowed |= set(re.findall(r"\x1b\[([0-9;]+)m", statusbar.model_text("Fable 5.1")))
        self.assertEqual(set(re.findall(r"\x1b\[([0-9;]+)m", text)) - allowed, set())


class ProgramTest(unittest.TestCase):
    def run_bar(self, stdin, columns="120"):
        # The window is pinned so the rows read the same whatever this machine's settings say.
        env = dict(os.environ, COLUMNS=columns, CLAUDE_CODE_AUTO_COMPACT_WINDOW="300000")
        p = subprocess.run([sys.executable, "-I", "-S", os.path.join(ROOT, "statusbar.py")], input=stdin, capture_output=True, text=True, encoding="utf-8", env=env)
        return p.returncode, p.stdout

    def test_demo_prints_one_row(self):
        code, out = self.run_bar(json.dumps(statusbar.DEMO))
        self.assertEqual(code, 0)
        self.assertEqual(len(out.rstrip("\n").split("\n")), 1)
        self.assertIn("42%", out)
        self.assertIn("267k", out)

    def test_columns_60_keeps_context_and_model(self):
        # Review Focus 3: the real program, COLUMNS parsing and MARGIN included, at a 60-column terminal.
        code, out = self.run_bar(json.dumps(statusbar.DEMO), columns="60")
        self.assertEqual(code, 0)
        row = statusbar.plain(out.rstrip("\n"))
        self.assertNotIn("\n", row)
        self.assertLessEqual(len(row), 56)
        self.assertIn("Opus", row)
        self.assertIn("main", row)
        self.assertIn("42%", row)
        self.assertIn("high", row)  # the effort stays with the model, so the repo gives up its owner, then most letters
        self.assertTrue(row.lstrip().startswith("c…"), row)

    def run_bar_at_home(self, data, home, columns="60"):
        env = dict(os.environ, COLUMNS=columns, CLAUDE_CODE_AUTO_COMPACT_WINDOW="300000", HOME=home, USERPROFILE=home)
        p = subprocess.run([sys.executable, "-I", "-S", os.path.join(ROOT, "statusbar.py")], input=json.dumps(data), capture_output=True, text=True, encoding="utf-8", env=env)
        return p.returncode, p.stdout

    def test_writes_the_dropped_pieces_for_the_session(self):
        # The mod draws these on Claude Code's own hint line, so they go to a file named by the session.
        home = tempfile.mkdtemp()
        try:
            workspace = dict(statusbar.DEMO["workspace"], current_dir=github_checkout(self))
            code, out = self.run_bar_at_home(dict(statusbar.DEMO, workspace=workspace, session_id="abc-123"), home)
            self.assertEqual(code, 0)
            self.assertEqual(len(out.rstrip("\n").split("\n")), 1)
            with open(os.path.join(home, ".claude", "statusbar-overflow", "abc-123.json"), encoding="utf-8") as f:
                record = json.load(f)
            self.assertEqual(record["columns"], 60)
            texts = ["".join(span["text"] for span in piece) for piece in record["pieces"]]
            self.assertIn("$ 1.23", texts)
            self.assertNotIn("Opus", "".join(texts))
            self.assertEqual(record["pull"], "https://github.com/Doofess/claude-setup/pull/")
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_pull_url_is_github_only(self):
        repo = {"workspace": {"current_dir": tempfile.gettempdir(), "repo": {"owner": "a", "name": "b"}}}
        with mock.patch.object(statusbar, "origin_remote", return_value=None):
            self.assertEqual(statusbar.pull_url(repo), "https://github.com/a/b/pull/")
            self.assertIsNone(statusbar.pull_url({"workspace": {"current_dir": tempfile.gettempdir()}}))
        with mock.patch.object(statusbar, "origin_remote", return_value=("gitlab", "a/b")):
            self.assertIsNone(statusbar.pull_url({"workspace": {"current_dir": "."}}))

    def test_no_session_id_writes_nothing(self):
        home = tempfile.mkdtemp()
        try:
            code, _ = self.run_bar_at_home(statusbar.DEMO, home)
            self.assertEqual(code, 0)
            self.assertFalse(os.path.exists(os.path.join(home, ".claude")))
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_old_overflow_files_are_pruned(self):
        folder = tempfile.mkdtemp()
        try:
            now = time.time()
            for name, age in (("old.json", 90_000), ("new.json", 100)):
                path = os.path.join(folder, name)
                open(path, "w").close()
                os.utime(path, (now - age, now - age))
            statusbar.prune_overflow(folder, now)
            self.assertEqual(sorted(os.listdir(folder)), ["new.json"])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_bad_stdin_prints_an_error_row(self):
        code, out = self.run_bar("not json")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("statusbar:"), out)

    def test_demo_labels_flag(self):
        p = subprocess.run([sys.executable, os.path.join(ROOT, "statusbar.py"), "--demo", "--labels"], capture_output=True, text=True, encoding="utf-8")
        self.assertIn("ctx", p.stdout)
        self.assertEqual([c for c in p.stdout if ord(c) > 0x2FFF], [])

    def test_demo_flag(self):
        p = subprocess.run([sys.executable, os.path.join(ROOT, "statusbar.py"), "--demo"], capture_output=True, text=True, encoding="utf-8")
        self.assertIn("12%  112k/967k", statusbar.plain(p.stdout))  # the 1M window less its 33k headroom

    def test_demo_ignores_the_machines_window(self):
        env = dict(os.environ, CLAUDE_CODE_AUTO_COMPACT_WINDOW="200000")
        p = subprocess.run([sys.executable, os.path.join(ROOT, "statusbar.py"), "--demo"], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertIn("12%  112k/967k", statusbar.plain(p.stdout))

    def test_demo_json_resets_count_from_now(self):
        # The installer feeds this JSON to the real command at the real time, so the resets must lie ahead of now.
        before = time.time()
        p = subprocess.run([sys.executable, os.path.join(ROOT, "statusbar.py"), "--demo-json"], capture_output=True, text=True, encoding="utf-8")
        sample = json.loads(p.stdout)
        limits = sample.pop("rate_limits")
        expected = dict(statusbar.DEMO)
        expected.pop("rate_limits")
        self.assertEqual(sample, expected)
        self.assertAlmostEqual(limits["five_hour"]["resets_at"] - before, 2 * 3600 + 10 * 60, delta=30)
        self.assertAlmostEqual(limits["seven_day"]["resets_at"] - before, 3 * 86400 + 4 * 3600, delta=30)
        self.assertEqual(limits["five_hour"]["used_percentage"], 23)
        self.assertEqual(limits["seven_day"]["used_percentage"], 41)
