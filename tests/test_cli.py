# Copyright (C) 2017-2021, Raffaele Salmaso <raffaele@salmaso.org>
# Copyright (C) 2007, Enthought, Inc.
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
#  * Redistributions of source code must retain the above copyright notice, this
#    list of conditions and the following disclaimer.
#  * Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#  * Neither the name of Enthought, Inc. nor the names of its contributors may
#    be used to endorse or promote products derived from this software without
#    specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
# ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR
# ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
# (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
# ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
# (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
# SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

"""
Tests for the grin command-line surface: argument parsing, configuration
(including the GRIN_ARGS environment variable and color handling), the
get_filenames() file-stream generator, and end-to-end runs of main().
"""

import argparse
import io
import os
import re
from tempfile import TemporaryDirectory
from unittest import mock, TestCase

import grin.grin
from grin.grin import get_filenames, get_grin_arg_parser, get_grin_config
from grin.options import Options
from tests._helpers import build_tree, cd, IsolatedVCSEnvMixin, run_cli

# Files whose second line contains "needle", so grin matches on line 2.
NEEDLE_CONTENT = "a line\nthe needle here\nanother line\n"


def run_grin(*argv: str) -> str:
    return run_cli(grin.grin.main, "grin", *argv)


class GrinArgParserTestCase(TestCase):
    def parse(self, argv: list[str]) -> argparse.Namespace:
        return get_grin_arg_parser().parse_args(argv)

    def test_regex_flags_accumulate(self) -> None:
        args = self.parse(["-a", "-i", "foo"])
        self.assertIn(re.A, args.re_flags)
        self.assertIn(re.I, args.re_flags)

    def test_fixed_string_and_word(self) -> None:
        args = self.parse(["-F", "-w", "foo"])
        self.assertTrue(args.fixed_string)
        self.assertTrue(args.word_regexp)

    def test_context_options(self) -> None:
        self.assertEqual(self.parse(["-A", "2", "foo"]).after_context, 2)
        self.assertEqual(self.parse(["-B", "3", "foo"]).before_context, 3)
        self.assertEqual(self.parse(["-C", "4", "foo"]).context, 4)
        self.assertIsNone(self.parse(["foo"]).context)

    def test_output_flags(self) -> None:
        self.assertFalse(self.parse(["-N", "foo"]).show_line_numbers)
        self.assertFalse(self.parse(["--no-filename", "foo"]).show_filename)
        self.assertTrue(self.parse(["--emacs", "foo"]).show_emacs)
        self.assertFalse(self.parse(["-l", "foo"]).show_match)

    def test_jobs_and_include(self) -> None:
        self.assertEqual(self.parse(["-J", "4", "foo"]).jobs, 4)
        self.assertEqual(self.parse(["-I", "*.py", "foo"]).include, "*.py")

    def test_color_choice(self) -> None:
        self.assertEqual(self.parse(["--color", "always", "foo"]).color, "always")


class GrinConfigTestCase(TestCase):
    def test_context_sets_both_sides(self) -> None:
        options = get_grin_config(["grin", "-C", "2", "foo"])
        self.assertEqual(options.before_context, 2)
        self.assertEqual(options.after_context, 2)

    def test_jobs_and_regex_mapped(self) -> None:
        options = get_grin_config(["grin", "-J", "3", "foo"])
        self.assertEqual(options.jobs, 3)
        self.assertEqual(options.regex, "foo")

    def test_grin_args_env_is_prepended(self) -> None:
        with mock.patch("sys.argv", ["grin", "foo"]), mock.patch.dict(os.environ, {"GRIN_ARGS": "-i"}):
            options = get_grin_config(None)
        self.assertIn(re.I, options.re_flags)

    def test_force_color_enables_color_without_tty(self) -> None:
        options = get_grin_config(["grin", "--force-color", "foo"])
        self.assertTrue(options.use_color)

    def test_no_color_disables_color(self) -> None:
        with mock.patch("sys.stdout.isatty", return_value=True):
            options = get_grin_config(["grin", "--no-color", "foo"])
        self.assertFalse(options.use_color)

    def test_color_follows_tty_detection(self) -> None:
        with mock.patch("sys.stdout.isatty", return_value=True), mock.patch.dict(os.environ, {"TERM": "xterm"}):
            self.assertTrue(get_grin_config(["grin", "foo"]).use_color)
        with mock.patch("sys.stdout.isatty", return_value=False), mock.patch.dict(os.environ, {"TERM": "xterm"}):
            self.assertFalse(get_grin_config(["grin", "foo"]).use_color)

    def test_dumb_terminal_disables_color(self) -> None:
        with mock.patch("sys.stdout.isatty", return_value=True), mock.patch.dict(os.environ, {"TERM": "dumb"}):
            self.assertFalse(get_grin_config(["grin", "foo"]).use_color)


class GetFilenamesTestCase(IsolatedVCSEnvMixin):
    def setUp(self) -> None:
        super().setUp()
        self._tmp = TemporaryDirectory()
        self.root = self._tmp.name
        build_tree(self.root, ["a.py", "b.txt", "sub/c.py"], content=NEEDLE_CONTENT)
        self.addCleanup(self._tmp.cleanup)

    def _names(self, options: Options) -> list[str]:
        return sorted(os.path.basename(fn) for fn, _kind in get_filenames(options))

    def test_directory_is_walked(self) -> None:
        self.assertEqual(self._names(Options(files=[self.root])), ["a.py", "b.txt", "c.py"])

    def test_include_glob_filters(self) -> None:
        self.assertEqual(self._names(Options(files=[self.root], include="*.py")), ["a.py", "c.py"])

    def test_explicit_file(self) -> None:
        path = os.path.join(self.root, "a.py")
        self.assertEqual(list(get_filenames(Options(files=[path]))), [(path, "text")])

    def test_stdin_dash_is_text(self) -> None:
        self.assertEqual(list(get_filenames(Options(files=["-"]))), [("-", "text")])

    def test_skips_empty_and_dev_null(self) -> None:
        path = os.path.join(self.root, "a.py")
        names = [fn for fn, _ in get_filenames(Options(files=["", "/dev/null", path]))]
        self.assertEqual(names, [path])

    def test_empty_defaults_to_cwd(self) -> None:
        with cd(self.root):
            self.assertEqual(self._names(Options()), ["a.py", "b.txt", "c.py"])

    def test_files_from_file_path(self) -> None:
        # The listing names exactly a.py and c.py, so only those two are yielded
        # (the default include="*" does not filter here).
        listing = os.path.join(self.root, "list.txt")
        targets = [os.path.join(self.root, "a.py"), os.path.join(self.root, "sub", "c.py")]
        with open(listing, "w", encoding="utf-8") as fp:
            fp.write("\n".join(targets) + "\n")
        names = sorted(os.path.basename(fn) for fn, _ in get_filenames(Options(files_from_file=listing)))
        self.assertEqual(names, ["a.py", "c.py"])

    def test_files_from_stdin(self) -> None:
        path = os.path.join(self.root, "a.py")
        with mock.patch("sys.stdin", io.StringIO(path + "\n")):
            names = list(get_filenames(Options(files_from_file="-")))
        self.assertEqual(names, [(path, "text")])

    def test_files_from_stdin_null_separated(self) -> None:
        targets = [os.path.join(self.root, "a.py"), os.path.join(self.root, "b.txt")]
        # null mode: paths are NUL-joined (no newlines) and must split on NUL.
        on = Options(files_from_file="-", null_separated=True)
        with mock.patch("sys.stdin", io.StringIO("\0".join(targets))):
            names = sorted(os.path.basename(fn) for fn, _ in get_filenames(on))
        self.assertEqual(names, ["a.py", "b.txt"])

        # Control: the SAME two paths newline-joined, in line mode, must also be
        # read as two files. Together these pin the delimiter to each mode -- an
        # implementation hardcoded to one delimiter fails one of the two cases
        # (the cross combinations would yield a single bogus path -> no files).
        off = Options(files_from_file="-", null_separated=False)
        with mock.patch("sys.stdin", io.StringIO("\n".join(targets) + "\n")):
            names = sorted(os.path.basename(fn) for fn, _ in get_filenames(off))
        self.assertEqual(names, ["a.py", "b.txt"])

    def test_missing_files_from_file_raises(self) -> None:
        with self.assertRaises(IOError):
            list(get_filenames(Options(files_from_file=os.path.join(self.root, "nope"))))

    def test_sys_path_entries_are_searched(self) -> None:
        with mock.patch("sys.path", [self.root]):
            self.assertEqual(self._names(Options(sys_path=True, include="*.py")), ["a.py", "c.py"])


class GrinMainTestCase(IsolatedVCSEnvMixin):
    def setUp(self) -> None:
        super().setUp()
        self._tmp = TemporaryDirectory()
        self.root = self._tmp.name
        build_tree(self.root, ["a.py", "sub/c.py"], content=NEEDLE_CONTENT)
        self.addCleanup(self._tmp.cleanup)

    def test_matches_with_filename_and_line_number(self) -> None:
        output = run_grin("--no-color", "needle", self.root)
        self.assertIn("a.py", output)
        # default output is "<path>:\n    2 : the needle here\n" -- assert the
        # numbered match line, not just the filename header.
        self.assertIn("    2 : the needle here", output)

    def test_emacs_format(self) -> None:
        output = run_grin("--no-color", "--emacs", "needle", os.path.join(self.root, "a.py"))
        path = os.path.join(self.root, "a.py")
        self.assertIn("%s:2: the needle here" % path, output)

    def test_files_with_matches_only(self) -> None:
        output = run_grin("--no-color", "-l", "needle", self.root)
        self.assertIn("a.py", output)
        self.assertNotIn("needle here", output)

    def test_no_match_produces_no_output(self) -> None:
        self.assertEqual(run_grin("--no-color", "zzznomatch", self.root), "")
