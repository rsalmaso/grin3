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

"""Honor ignore files (.gitignore, .ignore, .hgignore) while walking a tree.

`.gitignore` and `.ignore` use the gitwildmatch syntax (via ``pathspec``) and
nest per-directory; `.ignore` is read after `.gitignore` so it takes
precedence. `.gitignore` syntax also covers Jujutsu and Sapling, which read the
same files. `.hgignore` (Mercurial) uses a different, root-level syntax with
``syntax: glob|regexp`` sections (default regexp) and no negation.

Beyond the tracked ignore files, grin also honors the per-repository and
user-global excludes of both VCSes, mirroring how ``git``/``hg`` themselves
combine them (in-tree files win over per-repo excludes, which win over global):

* git -- ``<repo>/.git/info/exclude`` (per repo) and ``core.excludesFile`` from
  the user/XDG git config (global; defaults to ``$XDG_CONFIG_HOME/git/ignore``).
* hg -- the ``[ui] ignore``/``ignore.*`` files named in ``<repo>/.hg/hgrc`` (per
  repo) and in the user/XDG ``hgrc`` (global).

Per-repo excludes are discovered while walking, so every repository inside the
search tree contributes its own. Globals are read once per search root.

Limitations: ignore files are read only at and below each search root -- grin
does not walk *up* to a repository root above the search root (its paths are
relative to the root and cannot express ``..``), so a repo's per-repo excludes
apply only when its root is at or below where the search starts.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import os
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathspec.pattern import Pattern

__all__ = ["IgnoreStack"]

# gitignore-syntax files, in increasing precedence (later wins).
GITIGNORE_FILES = (".gitignore", ".ignore")
HGIGNORE_FILE = ".hgignore"
GIT_DIR = ".git"
HG_DIR = ".hg"


@dataclass
class _Rule:
    """A single ignore rule, relative to ``base`` (a path relative to the search root)."""

    base: str
    include: bool  # True = ignore, False = negation (re-include)
    pattern: Pattern | None = None  # gitignore/glob rule (pathspec)
    regex: re.Pattern[str] | None = None  # .hgignore regexp rule

    def _relative(self, rel: str) -> str | None:
        """Return ``rel`` made relative to this rule's base, or None if not under it."""
        if not self.base:
            return rel
        prefix = self.base + "/"
        if rel.startswith(prefix):
            return rel[len(prefix) :]
        return None

    def matches(self, rel: str, is_dir: bool) -> bool:
        sub = self._relative(rel)
        if not sub:
            return False
        if self.pattern is not None:
            if self.pattern.match_file(sub):
                return True
            # Directory-only patterns ("build/") match only with a trailing slash.
            return is_dir and bool(self.pattern.match_file(sub + "/"))
        if self.regex is not None:
            return self.regex.search(sub) is not None
        return False


def _gitignore_rules(lines: list[str], base: str) -> list[_Rule]:
    from pathspec import GitIgnoreSpec

    rules: list[_Rule] = []
    try:
        patterns = GitIgnoreSpec.from_lines(lines).patterns
    except ValueError:
        # A single malformed line (e.g. a lone "!") makes pathspec reject the
        # whole file; git skips bad patterns, so compile line-by-line and drop
        # the offenders instead of aborting the search.
        patterns = []
        for line in lines:
            try:
                patterns.extend(GitIgnoreSpec.from_lines([line]).patterns)
            except ValueError:
                continue
    for pattern in patterns:
        # include is None for blank lines and comments.
        if pattern.include is not None:
            rules.append(_Rule(base=base, include=pattern.include, pattern=pattern))
    return rules


def _read_lines(path: str) -> list[str] | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as fp:
            return fp.read().splitlines()
    except OSError:
        return None


def load_dir_rules(dirpath: str, base: str, names: frozenset[str]) -> list[_Rule]:
    """Load .gitignore then .ignore rules from ``dirpath`` (relative to ``base``)."""
    rules: list[_Rule] = []
    for name in GITIGNORE_FILES:
        if name in names:
            lines = _read_lines(os.path.join(dirpath, name))
            if lines is not None:
                rules.extend(_gitignore_rules(lines, base))
    return rules


def _hgignore_rules(lines: list[str], base: str) -> list[_Rule]:
    """Parse Mercurial .hgignore-syntax ``lines`` into rules relative to ``base``."""
    rules: list[_Rule] = []
    glob_lines: list[str] = []
    syntax = "regexp"  # Mercurial's default
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.lower().startswith("syntax:"):
            value = stripped.split(":", 1)[1].strip().lower()
            syntax = "glob" if value.startswith("glob") else "regexp"
            continue
        if syntax == "glob":
            glob_lines.append(stripped)
        else:
            try:
                rules.append(_Rule(base=base, include=True, regex=re.compile(stripped)))
            except re.error:
                continue
    # hg glob patterns are rooted at the repo; approximate with gitwildmatch.
    rules.extend(_gitignore_rules(glob_lines, base))
    return rules


def load_hgignore(path: str, base: str = "") -> list[_Rule]:
    """Parse a Mercurial .hgignore file into rules relative to ``base``."""
    lines = _read_lines(path)
    return _hgignore_rules(lines, base) if lines is not None else []


def load_git_exclude(dirpath: str, base: str, names: frozenset[str]) -> list[_Rule]:
    """Load ``dirpath/.git/info/exclude`` when ``dirpath`` is a git repo root."""
    if GIT_DIR not in names:
        return []
    lines = _read_lines(os.path.join(dirpath, GIT_DIR, "info", "exclude"))
    return _gitignore_rules(lines, base) if lines is not None else []


def load_hg_repo_excludes(dirpath: str, base: str, names: frozenset[str]) -> list[_Rule]:
    """Load the ignore files named in ``dirpath/.hg/hgrc`` (hg repo-local config)."""
    if HG_DIR not in names:
        return []
    rules: list[_Rule] = []
    for path in _hg_ignore_paths(os.path.join(dirpath, HG_DIR, "hgrc")):
        path = os.path.expanduser(path)
        if not os.path.isabs(path):
            path = os.path.join(dirpath, path)
        rules.extend(load_hgignore(path, base))
    return rules


# --- user/XDG VCS config (read once, lowest precedence, applied tree-wide) ---


def _config_kv(path: str) -> Iterator[tuple[str, str, str]]:
    """Yield ``(section, key, value)`` from a git/hg-style INI config, lowercased
    section/key. Subsection headers (``[core "x"]``) collapse to their section."""
    lines = _read_lines(path)
    if lines is None:
        return
    section = ""
    for raw in lines:
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line[0] == "[":
            end = line.find("]")
            if end != -1:
                head = line[1:end].strip()
                section = (head.split()[0] if head else "").strip('"').lower()
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
                value = value[1:-1]
            yield section, key.strip().lower(), value


def _config_paths(env_var: str, xdg_parts: tuple[str, ...], home_name: str) -> list[str]:
    """Config file paths, lowest precedence first, honoring an env override."""
    override = os.environ.get(env_var)
    if override is not None:
        return [p for p in override.split(os.pathsep) if p]
    home = os.path.expanduser("~")
    xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    return [os.path.join(xdg, *xdg_parts), os.path.join(home, home_name)]


def load_git_global_excludes() -> list[_Rule]:
    """Load patterns from git's ``core.excludesFile`` (or its XDG default)."""
    excludes: str | None = None
    for cfg in _config_paths("GIT_CONFIG_GLOBAL", ("git", "config"), ".gitconfig"):
        for section, key, value in _config_kv(cfg):
            if section == "core" and key == "excludesfile":
                excludes = value  # a later config file wins
    if excludes is None:
        home = os.path.expanduser("~")
        xdg = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
        excludes = os.path.join(xdg, "git", "ignore")
    lines = _read_lines(os.path.expanduser(excludes))
    return _gitignore_rules(lines, "") if lines is not None else []


def _hg_ignore_paths(cfg_path: str) -> list[str]:
    """The ``[ui] ignore`` / ``ignore.*`` file paths declared in an hg config."""
    paths: list[str] = []
    for section, key, value in _config_kv(cfg_path):
        if section == "ui" and value and (key == "ignore" or key.startswith("ignore.")):
            paths.append(value)
    return paths


def load_hg_global_excludes() -> list[_Rule]:
    """Load the ignore files named by ``[ui] ignore`` in the user/XDG hg config."""
    rules: list[_Rule] = []
    for cfg in _config_paths("HGRCPATH", ("hg", "hgrc"), ".hgrc"):
        for path in _hg_ignore_paths(cfg):
            lines = _read_lines(os.path.expanduser(path))
            if lines is not None:
                rules.extend(_hgignore_rules(lines, ""))
    return rules


@dataclass
class IgnoreStack:
    """Accumulated ignore rules from a search root down to the current directory.

    Immutable: :meth:`push` returns a new stack. Rules are stored in order
    (root first, deeper directories later) and evaluated with git precedence:
    the last matching rule wins, so a deeper or later ``!`` negation re-includes.
    User-global excludes sit at the bottom; per-repo and in-tree rules added
    while walking override them.
    """

    rules: tuple[_Rule, ...] = ()

    @classmethod
    def for_root(cls, root: str) -> "IgnoreStack":
        # Globals only -- the lowest precedence. Per-directory ignore files and
        # per-repo excludes (including the root's own) are added by push().
        return cls(tuple(load_git_global_excludes()) + tuple(load_hg_global_excludes()))

    def push(self, dirpath: str, base: str, names: frozenset[str]) -> "IgnoreStack":
        # Lower precedence first: per-repo excludes, then in-tree ignore files,
        # so an in-tree .gitignore/.ignore overrides a per-repo exclude here.
        new_rules: list[_Rule] = []
        new_rules += load_git_exclude(dirpath, base, names)
        new_rules += load_hg_repo_excludes(dirpath, base, names)
        if HGIGNORE_FILE in names:
            new_rules += load_hgignore(os.path.join(dirpath, HGIGNORE_FILE), base)
        new_rules += load_dir_rules(dirpath, base, names)
        if not new_rules:
            return self
        return IgnoreStack(self.rules + tuple(new_rules))

    def match(self, rel: str, is_dir: bool) -> bool:
        ignored = False
        for rule in self.rules:
            if rule.matches(rel, is_dir):
                ignored = rule.include
        return ignored
