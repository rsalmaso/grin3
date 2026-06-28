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
Shared helpers for the grin test suite: a chdir context manager, a fixture-tree
builder, a CLI stdout-capture runner, and an environment-isolation mixin that
keeps the developer's real global git/hg ignore configuration out of tests that
walk directories with ignore handling enabled.
"""

import contextlib
import io
import os
from tempfile import TemporaryDirectory
from typing import Callable, Generator
from unittest import mock, TestCase


@contextlib.contextmanager
def cd(newdir: str) -> Generator[None, None, None]:
    """Temporarily change the working directory (restored even on exception)."""
    prevdir = os.getcwd()
    os.chdir(os.path.expanduser(newdir))
    try:
        yield
    finally:
        os.chdir(prevdir)


def build_tree(root: str, files: list[str] | dict[str, str], *, content: str = "x") -> None:
    """Create files under ``root`` (parent directories made as needed).

    ``files`` is either a list of ``/``-separated relative paths (each written
    with ``content``) or a mapping of relative path -> file contents."""
    entries = list(files.items()) if isinstance(files, dict) else [(rel, content) for rel in files]
    for rel, data in entries:
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path) or root, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fp:
            fp.write(data)


def run_cli(main: Callable[[list[str]], None], *argv: str) -> str:
    """Run a grin/grind ``main()`` with stdout captured, swallowing SystemExit."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.suppress(SystemExit):
        main(list(argv))
    return buf.getvalue()


class IsolatedVCSEnvMixin(TestCase):
    """Point the global git/hg config env at an empty home so the developer's
    real ~/.gitignore / global excludes never leak into walking tests.

    Mix this into any TestCase that walks a tree with ignore handling enabled
    (FileRecognizer(respect_ignore=True), or the default grin/grind paths where
    respect_ignore_files is True). Subclass setUp() must call super().setUp()."""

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
