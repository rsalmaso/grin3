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
Tests for the grind (find-like) command: argument parsing, configuration,
and end-to-end directory listing.

Note: grind's positional ``glob`` must come *before* ``--dirs`` on the command
line, because ``--dirs`` uses ``nargs="+"`` and would otherwise swallow it.
"""

import argparse
import contextlib
import io
import os
from tempfile import TemporaryDirectory
from unittest import mock, TestCase

import grin.grind
from grin.grind import get_grind_arg_parser, get_grind_config, print_null
from tests._helpers import build_tree, IsolatedVCSEnvMixin, run_cli


def run_grind(*argv: str) -> str:
    return run_cli(grin.grind.main, "grind", *argv)


def basenames(output: str, sep: str = "\n") -> list[str]:
    return sorted(os.path.basename(line) for line in output.split(sep) if line)


class GrindArgParserTestCase(TestCase):
    def parse(self, argv: list[str]) -> argparse.Namespace:
        return get_grind_arg_parser().parse_args(argv)

    def test_defaults(self) -> None:
        args = self.parse([])
        self.assertEqual(args.glob, "*")
        self.assertEqual(args.dirs, ["."])
        self.assertFalse(args.null_separated)
        self.assertTrue(args.respect_ignore_files)
        self.assertFalse(args.follow_symlinks)

    def test_glob_positional(self) -> None:
        self.assertEqual(self.parse(["*.py"]).glob, "*.py")

    def test_null_separated_flag(self) -> None:
        self.assertTrue(self.parse(["-0"]).null_separated)
        self.assertTrue(self.parse(["--null-separated"]).null_separated)

    def test_follow_flag(self) -> None:
        self.assertTrue(self.parse(["--follow"]).follow_symlinks)

    def test_no_skip_dirs_and_exts(self) -> None:
        self.assertEqual(self.parse(["-D"]).skip_dirs, "")
        self.assertEqual(self.parse(["-E"]).skip_exts, "")

    def test_no_ignore_flag(self) -> None:
        self.assertFalse(self.parse(["--no-ignore"]).respect_ignore_files)

    def test_dirs_accepts_multiple(self) -> None:
        self.assertEqual(self.parse(["--dirs", "a", "b"]).dirs, ["a", "b"])


class GrindConfigTestCase(TestCase):
    def test_config_maps_args(self) -> None:
        options = get_grind_config(["grind", "*.py", "--dirs", "x", "-0", "--no-ignore"])
        self.assertEqual(options.glob, "*.py")
        self.assertEqual(options.dirs, ["x"])
        self.assertTrue(options.null_separated)
        self.assertFalse(options.respect_ignore_files)

    def test_grind_args_env_is_prepended(self) -> None:
        # GRIND_ARGS is consumed only when argv is None (read from sys.argv).
        with mock.patch("sys.argv", ["grind", "*.py"]), mock.patch.dict(os.environ, {"GRIND_ARGS": "-0"}):
            options = get_grind_config(None)
        self.assertTrue(options.null_separated)
        self.assertEqual(options.glob, "*.py")


class PrintNullTestCase(TestCase):
    def test_writes_trailing_nul(self) -> None:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            print_null("some/file.txt")
        self.assertEqual(buf.getvalue(), "some/file.txt\0")


class GrindMainTestCase(IsolatedVCSEnvMixin):
    def setUp(self) -> None:
        super().setUp()
        self._tmp = TemporaryDirectory()
        self.root = self._tmp.name
        build_tree(self.root, ["a.py", "b.txt", "sub/c.py", "sub/d.txt"])
        self.addCleanup(self._tmp.cleanup)

    def test_lists_all_files_recursively(self) -> None:
        self.assertEqual(basenames(run_grind("*", "--dirs", self.root)), ["a.py", "b.txt", "c.py", "d.txt"])

    def test_glob_filters_by_basename(self) -> None:
        self.assertEqual(basenames(run_grind("*.py", "--dirs", self.root)), ["a.py", "c.py"])

    def test_null_separated_output(self) -> None:
        output = run_grind("-0", "*.py", "--dirs", self.root)
        self.assertTrue(output.endswith("\0"))
        self.assertNotIn("\n", output)
        self.assertEqual(basenames(output, sep="\0"), ["a.py", "c.py"])

    def test_respects_gitignore_by_default(self) -> None:
        with open(os.path.join(self.root, ".gitignore"), "w", encoding="utf-8") as fp:
            fp.write("b.txt\n")
        self.assertNotIn("b.txt", basenames(run_grind("*", "--dirs", self.root)))

    def test_no_ignore_disables_gitignore(self) -> None:
        with open(os.path.join(self.root, ".gitignore"), "w", encoding="utf-8") as fp:
            fp.write("b.txt\n")
        self.assertIn("b.txt", basenames(run_grind("--no-ignore", "*", "--dirs", self.root)))
