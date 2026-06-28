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
Test parallel search: results match a sequential run and stay in input order.
"""

import contextlib
import io
import os
import re
from tempfile import TemporaryDirectory
from unittest import mock, TestCase

import grin
import grin.grin
from grin.parallel import parallel_grep, resolve_jobs


def make_tree(root: str, count: int) -> None:
    for i in range(count):
        with open(os.path.join(root, f"f{i:03d}.txt"), "w", encoding="utf-8") as fp:
            fp.write(f"a line\nneedle {i}\nanother line\n")


def filenames(root: str) -> list[str]:
    return sorted(os.path.join(root, name) for name in os.listdir(root))


def grep(root: str, jobs: int) -> list[str]:
    grep_text = grin.GrepText(re.compile("needle"), grin.Options())
    options = grin.Options(regex="needle")  # for worker processes to rebuild
    return list(parallel_grep(grep_text, options, filenames(root), jobs))


class ParallelGrepTestCase(TestCase):
    def test_parallel_matches_sequential(self) -> None:
        with TemporaryDirectory() as root:
            make_tree(root, 40)
            self.assertEqual(grep(root, 4), grep(root, 1))

    def test_order_preserved(self) -> None:
        with TemporaryDirectory() as root:
            make_tree(root, 40)
            reports = grep(root, 4)
            self.assertEqual(len(reports), 40)
            for i, report in enumerate(reports):
                self.assertIn(f"needle {i}", report)

    def test_small_input_uses_sequential_path(self) -> None:
        with TemporaryDirectory() as root:
            make_tree(root, 3)  # below MIN_PARALLEL_FILES
            self.assertEqual(grep(root, 8), grep(root, 1))

    def test_resolve_jobs(self) -> None:
        self.assertEqual(resolve_jobs(3), 3)
        self.assertEqual(resolve_jobs(1), 1)
        self.assertGreaterEqual(resolve_jobs(0), 1)

    def test_resolve_jobs_auto_uses_cpu_count(self) -> None:
        with mock.patch("grin.parallel.os.cpu_count", return_value=7):
            self.assertEqual(resolve_jobs(0), 7)

    def test_resolve_jobs_auto_falls_back_to_one(self) -> None:
        # os.cpu_count() can return None; resolve_jobs must not return None.
        with mock.patch("grin.parallel.os.cpu_count", return_value=None):
            self.assertEqual(resolve_jobs(0), 1)


class GrinParallelOutputTestCase(TestCase):
    def _run(self, target: str, jobs: int) -> str:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.suppress(SystemExit):
            grin.grin.main(["grin", "--no-color", "-J", str(jobs), "needle", target])
        return buf.getvalue()

    def test_parallel_output_matches_sequential(self) -> None:
        with TemporaryDirectory() as root:
            make_tree(root, 40)
            os.mkdir(os.path.join(root, "sub"))
            make_tree(os.path.join(root, "sub"), 10)
            self.assertEqual(self._run(root, 8), self._run(root, 1))
            self.assertIn("needle 0", self._run(root, 1))
