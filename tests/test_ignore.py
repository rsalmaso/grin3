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
Test that grin honors .gitignore / .ignore / .hgignore files while walking.
"""

import os
from tempfile import TemporaryDirectory
from unittest import mock, TestCase

from grin import FileRecognizer


def build_tree(root: str, files: dict[str, str]) -> None:
    for rel, content in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fp:
            fp.write(content)


class _IsolatedEnvTestCase(TestCase):
    """Point the global git/hg config env at an empty home so the developer's
    real ~/.gitignore / global excludes never leak into the ignore tests."""

    def setUp(self) -> None:
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = tmp.name
        nowhere = os.path.join(home, "nonexistent")
        patcher = mock.patch.dict(
            os.environ,
            {
                "HOME": home,
                "XDG_CONFIG_HOME": os.path.join(home, "config"),
                "GIT_CONFIG_GLOBAL": nowhere,
                "HGRCPATH": nowhere,
            },
        )
        patcher.start()
        self.addCleanup(patcher.stop)


# (name, files-to-create, paths-that-must-be-ignored, paths-that-must-be-kept)
CASES: list[tuple[str, dict[str, str], set[str], set[str]]] = [
    (
        "gitignore glob, negation and directory",
        {
            ".gitignore": "*.log\n!keep.log\nbuild/\n",
            "a.log": "x",
            "keep.log": "x",
            "a.txt": "x",
            "build/x.txt": "x",
        },
        {"a.log", "build/x.txt"},
        {"keep.log", "a.txt"},
    ),
    (
        "anchored pattern matches only at root",
        {".gitignore": "/root.txt\n", "root.txt": "x", "sub/root.txt": "x"},
        {"root.txt"},
        {"sub/root.txt"},
    ),
    (
        "nested .gitignore in subdir",
        {
            ".gitignore": "*.tmp\n",
            "a.tmp": "x",
            "sub/.gitignore": "local\n",
            "sub/local": "x",
            "sub/keep.py": "x",
        },
        {"a.tmp", "sub/local"},
        {"sub/keep.py"},
    ),
    (
        ".ignore overrides .gitignore",
        {
            ".gitignore": "*.data\n",
            ".ignore": "!important.data\n",
            "a.data": "x",
            "important.data": "x",
        },
        {"a.data"},
        {"important.data"},
    ),
    (
        "hgignore glob and regexp sections",
        {
            ".hgignore": "syntax: glob\n*.orig\nsyntax: regexp\n\\.bak$\n",
            "f.orig": "x",
            "f.bak": "x",
            "f.txt": "x",
        },
        {"f.orig", "f.bak"},
        {"f.txt"},
    ),
    (
        "hgignore applies repo-wide (subdirs)",
        {".hgignore": "\\.pyc$\n", "sub/a.pyc": "x", "sub/a.py": "x"},
        {"sub/a.pyc"},
        {"sub/a.py"},
    ),
    (
        # A lone "!" is an invalid git pattern; pathspec rejects the whole file
        # for it. grin must skip the bad line (like git) instead of aborting the
        # walk, and the valid line in the same file must still apply.
        "invalid gitignore line is skipped, not fatal",
        {".gitignore": "!\n*.log\n", "a.log": "x", "a.txt": "x"},
        {"a.log"},
        {"a.txt"},
    ),
]


class IgnoreWalkTestCase(_IsolatedEnvTestCase):
    def _walk(self, files: dict[str, str], respect_ignore: bool) -> set[str]:
        with TemporaryDirectory() as root:
            build_tree(root, files)
            fr = FileRecognizer(respect_ignore=respect_ignore)
            return {os.path.relpath(path, root).replace(os.sep, "/") for path, _ in fr.walk(root)}

    def test_ignored_paths_are_skipped(self) -> None:
        for name, files, ignored, kept in CASES:
            with self.subTest(case=name):
                walked = self._walk(files, respect_ignore=True)
                self.assertEqual(walked & ignored, set(), "should be ignored")
                self.assertEqual(kept - walked, set(), "should be kept")

    def test_nothing_ignored_when_disabled(self) -> None:
        for name, files, ignored, kept in CASES:
            with self.subTest(case=name):
                walked = self._walk(files, respect_ignore=False)
                self.assertEqual((ignored | kept) - walked, set())


class RepoAndGlobalExcludesTestCase(_IsolatedEnvTestCase):
    """Per-repo (.git/info/exclude, .hg/hgrc) and user-global git/hg excludes."""

    def _walk(self, files: dict[str, str], env: dict[str, str] | None = None) -> set[str]:
        with TemporaryDirectory() as root:
            build_tree(root, files)
            # Skip the VCS dirs while walking (as grin does by default); the
            # excludes inside them are still read directly, not by recursing.
            with mock.patch.dict(os.environ, env or {}):
                fr = FileRecognizer(respect_ignore=True, skip_dirs={".git", ".hg"})
                return {os.path.relpath(path, root).replace(os.sep, "/") for path, _ in fr.walk(root)}

    def test_git_info_exclude_is_per_repo(self) -> None:
        walked = self._walk(
            {
                "repo1/.git/info/exclude": "*.log\n",
                "repo1/a.log": "x",
                "repo1/keep.py": "x",
                "repo2/a.log": "x",  # different dir, no .git -> not affected
            },
        )
        self.assertNotIn("repo1/a.log", walked)
        self.assertIn("repo1/keep.py", walked)
        self.assertIn("repo2/a.log", walked)

    def test_git_global_excludesfile(self) -> None:
        with TemporaryDirectory() as cfg:
            ignore = os.path.join(cfg, "ignore")
            with open(ignore, "w", encoding="utf-8") as fp:
                fp.write("*.tmp\n")
            gitconfig = os.path.join(cfg, "gitconfig")
            with open(gitconfig, "w", encoding="utf-8") as fp:
                fp.write(f"[core]\n\texcludesfile = {ignore}\n")
            walked = self._walk({"a.tmp": "x", "a.py": "x"}, env={"GIT_CONFIG_GLOBAL": gitconfig})
        self.assertNotIn("a.tmp", walked)
        self.assertIn("a.py", walked)

    def test_git_global_excludes_xdg_default(self) -> None:
        with TemporaryDirectory() as xdg:
            gitdir = os.path.join(xdg, "git")
            os.makedirs(gitdir)
            with open(os.path.join(gitdir, "ignore"), "w", encoding="utf-8") as fp:
                fp.write("*.tmp\n")
            # No excludesFile set -> git falls back to $XDG_CONFIG_HOME/git/ignore.
            walked = self._walk(
                {"a.tmp": "x", "a.py": "x"},
                env={"XDG_CONFIG_HOME": xdg, "GIT_CONFIG_GLOBAL": os.path.join(xdg, "none")},
            )
        self.assertNotIn("a.tmp", walked)
        self.assertIn("a.py", walked)

    def test_hg_global_excludes(self) -> None:
        with TemporaryDirectory() as cfg:
            hgignore = os.path.join(cfg, "hgignore")
            with open(hgignore, "w", encoding="utf-8") as fp:
                fp.write("syntax: glob\n*.bak\n")
            hgrc = os.path.join(cfg, "hgrc")
            with open(hgrc, "w", encoding="utf-8") as fp:
                fp.write(f"[ui]\nignore = {hgignore}\n")
            walked = self._walk({"a.bak": "x", "a.py": "x"}, env={"HGRCPATH": hgrc})
        self.assertNotIn("a.bak", walked)
        self.assertIn("a.py", walked)

    def test_hg_repo_local_config_ignore(self) -> None:
        walked = self._walk(
            {
                "repo/.hg/hgrc": "[ui]\nignore.extra = extra.hgignore\n",
                "repo/extra.hgignore": "syntax: glob\n*.orig\n",
                "repo/a.orig": "x",
                "repo/a.py": "x",
            },
        )
        self.assertNotIn("repo/a.orig", walked)
        self.assertIn("repo/a.py", walked)
