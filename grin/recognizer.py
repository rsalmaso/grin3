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

from dataclasses import dataclass, field
import fnmatch
import gzip
import os
import stat
from typing import Generator, IO

from .ignore import IgnoreStack
from .options import Options
from .types import DirEntry
from .utils import is_binary_string

__all__ = ["FileRecognizer", "get_recognizer"]

# gzip magic header bytes.
GZIP_MAGIC = b"\037\213"


@dataclass
class FileRecognizer:
    """Configurable way to determine what kind of file something is.

    Attributes
    ----------
    skip_hidden_dirs : bool
        Whether to skip recursing into hidden directories, i.e. those starting
        with a "." character.
    skip_hidden_files : bool
        Whether to skip hidden files.
    skip_dirs : container of str
        A list of directory names to skip. For example, one might want to skip
        directories named "CVS".
    skip_exts : container of str
        A list of file extensions to skip. For example, some file names like
        ".so" are known to be binary and one may want to always skip them.
    skip_symlink_dirs : bool
        Whether to skip symlinked directories.
    skip_symlink_files : bool
        Whether to skip symlinked files.
    binary_bytes : int
        The number of bytes to check at the beginning and end of a file for
        binary characters.
    include : str | None
        fnmatch pattern to match file names against
    """

    skip_hidden_dirs: bool = False
    skip_hidden_files: bool = False
    skip_dirs: set[str] = field(default_factory=set)
    skip_exts: set[str] = field(default_factory=set)
    skip_symlink_dirs: bool = True
    skip_symlink_files: bool = True
    binary_bytes: int = 4096
    include: str | None = None
    respect_ignore: bool = False
    sniff_contents: bool = True
    skip_exts_simple: set[str] = field(init=False)
    skip_exts_endswith: list[str] = field(init=False)

    def __post_init__(self) -> None:
        # For speed, split extensions into the simple ones, that are
        # compatible with os.path.splitext and hence can all be
        # checked for in a single set-lookup, and the weirdos that
        # can't and therefore must be checked for one at a time.
        self.skip_exts_simple = set()
        self.skip_exts_endswith = list()
        for ext in self.skip_exts:
            if os.path.splitext("foo.bar" + ext)[1] == ext:
                self.skip_exts_simple.add(ext)
            else:
                self.skip_exts_endswith.append(ext)

    def is_binary(self, filename: str) -> bool:
        """Determine if a given file is binary or not.

        Parameters
        ----------
        filename : str

        Returns
        -------
        is_binary : bool
        """
        with open(filename, "rb") as fp:
            return self._is_binary_file(fp)

    def _is_binary_file(self, f: gzip.GzipFile | IO[bytes]) -> bool:
        """Determine if a given filelike object has binary data or not.

        Parameters
        ----------
        f : filelike object

        Returns
        -------
        is_binary : bool
        """
        try:
            data = f.read(self.binary_bytes)
        except Exception:
            # When trying to read from something that looks like a gzipped file,
            # it may be corrupt. If we do get an error, assume that the file is binary.
            return True
        return is_binary_string(data)

    def is_gzipped_text(self, filename: str) -> bool:
        """Determine if a given file is a gzip-compressed text file or not.

        If the uncompressed file is binary and not text, then this will return
        False.

        Parameters
        ----------
        filename : str

        Returns
        -------
        is_gzipped_text : bool
        """
        is_gzipped_text = False
        with open(filename, "rb") as binary_file:
            marker = binary_file.read(2)

        if marker == GZIP_MAGIC:
            with gzip.open(filename) as gzip_file:
                try:
                    is_gzipped_text = not self._is_binary_file(gzip_file)
                except IOError:
                    # We saw the GZIP_MAGIC marker, but it is not actually a gzip
                    # file.
                    is_gzipped_text = False
        return is_gzipped_text

    def recognize(self, filename: str, direntry: DirEntry = None) -> str:
        """Determine what kind of thing a filename represents.

        It will also determine what a directory walker should do with the
        file:

            'text' :
                It should should be grepped for the pattern and the matching
                lines displayed.
            'binary' :
                The file is binary and should be either ignored or grepped
                without displaying the matching lines depending on the
                configuration.
            'gzip' :
                The file is gzip-compressed and should be grepped while
                uncompressing.
            'directory' :
                The filename refers to a readable and executable directory that
                should be recursed into if we are configured to do so.
            'link' :
                The filename refers to a symlink that should be skipped.
            'unreadable' :
                The filename cannot be read (and also, in the case of
                directories, is not executable either).
            'skip' :
                The filename, whether a directory or a file, should be skipped
                for any other reason.

        Parameters
        ----------
        filename : str

        Returns
        -------
        kind : str
        """
        try:
            if direntry is None:
                st_mode = os.stat(filename).st_mode
                if stat.S_ISREG(st_mode):
                    return self.recognize_file(filename, None)
                elif stat.S_ISDIR(st_mode):
                    return self.recognize_directory(filename, None)
                else:
                    # We're only interested in regular files and directories.
                    # A named pipe in particular would be problematic, because
                    # it would cause open() to hang indefinitely.
                    return "skip"
            else:
                if direntry.is_file():
                    return self.recognize_file(filename, direntry)
                elif direntry.is_dir():
                    return self.recognize_directory(filename, direntry)
                else:
                    return "skip"
        except (OSError, ValueError):
            # OSError: the usual "cannot stat/read" case. ValueError: os.stat
            # rejects a path with an embedded NUL ("embedded null character in
            # path") -- a malformed entry (e.g. from --files-from-file) must be
            # skipped, not abort the whole walk.
            return "unreadable"

    def recognize_directory(self, filename: str, direntry: DirEntry = None) -> str:
        """Determine what to do with a directory."""
        basename = os.path.split(filename)[-1]
        if self.skip_hidden_dirs and basename.startswith(".") and basename not in (".", ".."):
            return "skip"
        if self.skip_symlink_dirs:
            if direntry is None:
                if os.path.islink(filename):
                    return "link"
            else:
                if direntry.is_symlink():
                    return "link"
        if basename in self.skip_dirs:
            return "skip"
        return "directory"

    def recognize_file(self, filename: str, direntry: DirEntry = None) -> str:
        """Determine what to do with a file."""
        basename = os.path.split(filename)[-1]
        if self.skip_hidden_files and basename.startswith("."):
            return "skip"
        if self.skip_symlink_files:
            if direntry is None:
                if os.path.islink(filename):
                    return "link"
            else:
                if direntry.is_symlink():
                    return "link"

        if self.include is not None:
            if not fnmatch.fnmatch(basename, self.include):
                return "skip"

        filename_nc = os.path.normcase(filename)
        ext = os.path.splitext(filename_nc)[1]
        if ext in self.skip_exts_simple or ext.startswith(".~"):
            return "skip"
        for ext in self.skip_exts_endswith:
            if filename_nc.endswith(ext):
                return "skip"
        if not self.sniff_contents:
            # Defer binary/gzip detection to the reader, so the file is opened
            # only once (see GrepText.grep_path). The candidate is reported as
            # "text"; binary content is skipped at read time.
            return "text"
        try:
            if self.is_binary(filename):
                if self.is_gzipped_text(filename):
                    return "gzip"
                else:
                    return "binary"
            else:
                return "text"
        except (OSError, IOError):
            return "unreadable"

    def walk(self, startpath: str, direntry: DirEntry = None) -> Generator[tuple[str, str], None, None]:
        """Walk the tree from a given start path yielding all of the files (not
        directories) and their kinds underneath it depth first.

        Paths which are recognized as 'skip', 'link', or 'unreadable' will
        simply be passed over without comment.

        Parameters
        ----------
        startpath : str

        When ``respect_ignore`` is set, .gitignore/.ignore/.hgignore files
        encountered at and below ``startpath`` are honored, along with each
        repo's per-repo excludes (git ``.git/info/exclude``, hg ``.hg/hgrc``)
        and the user-global git/hg excludes (the start path itself is never
        ignored). See :mod:`grin.ignore`.

        Yields
        ------
        filename : str
        kind : str
        """
        ignore = IgnoreStack.for_root(startpath) if self.respect_ignore else None
        yield from self._walk(startpath, direntry, ignore, startpath)

    def _walk(
        self,
        startpath: str,
        direntry: DirEntry,
        ignore: IgnoreStack | None,
        relbase: str,
    ) -> Generator[tuple[str, str], None, None]:
        # ``relbase`` is the POSIX path of ``startpath`` relative to the search
        # root (""/at the root). It is threaded down the recursion so we never
        # call the costly os.path.relpath()/abspath() per entry.
        kind = self.recognize(startpath, direntry)
        if kind in ("binary", "text", "gzip"):
            yield startpath, kind
            # Not a directory, so there is no need to recurse.
            return
        if kind != "directory":
            return
        try:
            entries = sorted(os.scandir(startpath), key=lambda e: e.name)
        except OSError:
            return
        if ignore is not None:
            # Pass the entry names so push() reads only the ignore/config files
            # that actually exist here (and detects .git/.hg repo roots) without
            # a blind open() per directory.
            ignore = ignore.push(startpath, relbase, frozenset(entry.name for entry in entries))
        for entry in entries:
            path = os.path.join(startpath, entry.name)
            rel = entry.name if not relbase else f"{relbase}/{entry.name}"
            if ignore is not None:
                try:
                    is_dir = entry.is_dir()
                except OSError:
                    is_dir = False
                if ignore.match(rel, is_dir):
                    continue
            yield from self._walk(path, entry, ignore, rel)


def get_recognizer(options: Options, sniff_contents: bool = True) -> FileRecognizer:
    """Get the file recognizer object from the configured options.

    Pass ``sniff_contents=False`` when the caller reads each file itself and can
    classify binary/gzip from the first block (the grin CLI does this for a
    single open per file); ``grind`` keeps the default so it can exclude binary
    files without reading them twice.
    """

    # always convert to set
    skip_dirs = set(
        [x for x in options.skip_dirs.split(",") if x] if isinstance(options.skip_dirs, str) else options.skip_dirs,
    )
    skip_exts = set(
        [x for x in options.skip_exts.split(",") if x] if isinstance(options.skip_exts, str) else options.skip_exts,
    )

    # handle deprecated --[no-]-skip-backup-files option
    if options.skip_backup_files:
        skip_exts.add("~")
    elif not options.skip_backup_files:
        try:
            skip_exts.remove("~")
        except KeyError:
            pass

    return FileRecognizer(
        skip_hidden_files=options.skip_hidden_files,
        skip_hidden_dirs=options.skip_hidden_dirs,
        skip_dirs=skip_dirs,
        skip_exts=skip_exts,
        skip_symlink_files=options.skip_symlink_files,
        skip_symlink_dirs=options.skip_symlink_dirs,
        include=options.include,
        respect_ignore=options.respect_ignore_files,
        sniff_contents=sniff_contents,
    )
