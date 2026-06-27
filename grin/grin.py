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

import argparse
from dataclasses import dataclass
import fnmatch
import os
import re
import shlex
import sys
from typing import Iterator

from .main import GrepText
from .options import Options
from .parallel import parallel_grep
from .recognizer import get_recognizer
from .utils import deprecate_option, get_regex

__all__ = ["get_filenames", "get_grin_arg_parser"]


@dataclass
class GrinOptions(Options):
    pass


def get_filenames(options: Options, sniff_contents: bool = True) -> Iterator[tuple[str, str]]:
    """Generate the filenames to grep.

    Parameters
    ----------
    args : Options
        The commandline arguments object.

    Yields
    ------
    filename : str
    kind : either 'text' or 'gzip'
        What kind of file it is.

    Raises
    ------
    IOError if a requested file cannot be found.
    """
    files = []
    # If the user has given us a file with filenames, consume them first.
    if options.files_from_file is not None:
        if options.files_from_file == "-":
            files_file = sys.stdin
            should_close = False
        elif os.path.exists(options.files_from_file):
            files_file = open(options.files_from_file)
            should_close = True
        else:
            raise IOError(2, "No such file: %r" % options.files_from_file)

        try:
            # Remove ''
            # XXX: how can I detect bad filenames? One user accidentally ran
            # grin -f against a binary file and got an unhelpful error message
            # later.
            if options.null_separated:
                files.extend([x.strip() for x in files_file.read().split("\0")])
            else:
                files.extend([x.strip() for x in files_file])
        finally:
            if should_close:
                files_file.close()

    # Now add the filenames provided on the command line itself.
    files.extend(options.files)
    if options.sys_path:
        files.extend(sys.path)
    # Make sure we don't have any empty strings lying around.
    # Also skip certain special null files which may be added by programs like
    # Emacs.
    if sys.platform == "win32":
        upper_bad: set[str] = set(["NUL:", "NUL"])
        raw_bad: set[str] = set([""])
    else:
        upper_bad: set[str] = set()
        raw_bad: set[str] = set(["", "/dev/null"])
    files = [fn for fn in files if fn not in raw_bad and fn.upper() not in upper_bad]
    if len(files) == 0:
        # Add the current directory at least.
        files = ["."]

    # Go over our list of filenames and see if we can recognize each as
    # something we want to grep.
    fr = get_recognizer(options, sniff_contents=sniff_contents)
    for fn in files:
        # Special case text stdin.
        if fn == "-":
            yield fn, "text"
            continue
        kind = fr.recognize(fn, None)
        if kind in ("text", "gzip") and fnmatch.fnmatch(os.path.basename(fn), options.include):
            yield fn, kind
        elif kind == "directory":
            for filename, k in fr.walk(fn):
                if k in ("text", "gzip") and fnmatch.fnmatch(os.path.basename(filename), options.include):
                    yield filename, k
        # XXX: warn about other files?
        # XXX: handle binary?


def get_grin_arg_parser(parser: argparse.ArgumentParser | None = None) -> argparse.ArgumentParser:
    """Create the command-line parser."""
    from . import __version__

    if parser is None:
        parser = argparse.ArgumentParser(
            description="Search text files for a given regex pattern.",
            epilog="To show DEPRECATED options add --help-verbose option.",
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )

    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version="grin %s" % __version__,
        help="show program's version number and exit",
    )
    parser.add_argument(
        "-a",
        "--ascii",
        action="append_const",
        dest="re_flags",
        const=re.A,
        default=[],
        help="force ASCII-only definitions of digits, word boundaries, etc",
    )
    parser.add_argument(
        "-i",
        "--ignore-case",
        action="append_const",
        dest="re_flags",
        const=re.I,
        default=[],
        help="ignore case in the regex",
    )
    parser.add_argument(
        "-F",
        "--fixed-string",
        action="store_true",
        dest="fixed_string",
        default=False,
        help="search pattern is fixed string, not regex",
    )
    parser.add_argument(
        "-w",
        "--word-regexp",
        action="store_true",
        dest="word_regexp",
        default=False,
        help="match pattern only on word boundaries",
    )
    parser.add_argument(
        "-A",
        "--after-context",
        default=0,
        type=int,
        help="the number of lines of context to show after the match [default=%(default)r]",
    )
    parser.add_argument(
        "-B",
        "--before-context",
        default=0,
        type=int,
        help="the number of lines of context to show before the match [default=%(default)r]",
    )
    parser.add_argument(
        "-C",
        "--context",
        type=int,
        help="the number of lines of context to show on either side of the match",
    )
    parser.add_argument(
        "-I",
        "--include",
        default="*",
        help="only search in files matching this glob [default=%(default)r]",
    )
    parser.add_argument(
        "-n",
        "--line-number",
        action="store_true",
        dest="show_line_numbers",
        default=True,
        help=deprecate_option("show the line numbers [DEPRECATED]"),
    )
    parser.add_argument(
        "-N",
        "--no-line-number",
        action="store_false",
        dest="show_line_numbers",
        help="do not show the line numbers",
    )
    parser.add_argument(
        "-H",
        "--with-filename",
        action="store_true",
        dest="show_filename",
        default=True,
        help=deprecate_option("show the filenames of files that match [DEPRECATED]"),
    )
    parser.add_argument(
        "--without-filename",
        action="store_false",
        dest="show_filename",
        help=deprecate_option("do not show the filenames of files that match [DEPRECATED]"),
    )
    parser.add_argument(
        "--no-filename",
        action="store_false",
        dest="show_filename",
        help="do not show the filenames of files that match (was --without-filename)",
    )
    parser.add_argument(
        "--emacs",
        action="store_true",
        dest="show_emacs",
        help="print the filename with every match for easier parsing by e.g. Emacs",
    )
    parser.add_argument(
        "-l",
        "--files-with-matches",
        action="store_false",
        dest="show_match",
        help="show only the filenames and not the texts of the matches",
    )
    parser.add_argument(
        "-L",
        "--files-without-matches",
        action="store_true",
        dest="show_match",
        default=False,
        help="show the matches with the filenames",
    )
    parser.add_argument(
        "--color",
        choices=["auto", "no", "always"],
        default="auto",
        help="use color output [default=%(default)s]",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        default=sys.platform == "win32",
        help=deprecate_option("do not use colorized output [default if piping the output] DEPRECATED"),
    )
    parser.add_argument(
        "--use-color",
        action="store_false",
        dest="no_color",
        help=deprecate_option("use colorized output [default if outputting to a terminal] DEPRECATED"),
    )
    parser.add_argument(
        "--force-color",
        action="store_true",
        help=deprecate_option(
            "always use colorized output even when piping to something that may not be able to handle it [DEPRECATED]",
        ),
    )
    parser.add_argument(
        "-s",
        "--no-skip-hidden-files",
        dest="skip_hidden_files",
        action="store_false",
        help="do not skip .hidden files",
    )
    parser.add_argument(
        "--skip-hidden-files",
        dest="skip_hidden_files",
        action="store_true",
        default=True,
        help=deprecate_option("do skip .hidden files [DEPRECATED]"),
    )
    parser.add_argument(
        "-b",
        "--no-skip-backup-files",
        dest="skip_backup_files",
        action="store_false",
        help=deprecate_option("do not skip backup~ files [DEPRECATED edit --skip-exts]"),
    )
    parser.add_argument(
        "--skip-backup-files",
        dest="skip_backup_files",
        action="store_true",
        default=True,
        help=deprecate_option("do skip backup~ files [default] [DEPRECATED edit --skip-exts]"),
    )
    parser.add_argument(
        "-S",
        "--no-skip-hidden-dirs",
        action="store_false",
        dest="skip_hidden_dirs",
        help="do not skip .hidden directories",
    )
    parser.add_argument(
        "--skip-hidden-dirs",
        dest="skip_hidden_dirs",
        default=True,
        action="store_true",
        help=deprecate_option("do skip .hidden directories [DEPRECATED]"),
    )
    parser.add_argument(
        "-d",
        "--skip-dirs",
        default="CVS,RCS,SCCS,.svn,.hg,.bzr,.git,.jj,.sl,.pijul,_darcs,build,dist,target,node_modules",
        help="comma-separated list of directory names to skip [default=%(default)r]",
    )
    parser.add_argument(
        "-D",
        "--no-skip-dirs",
        dest="skip_dirs",
        action="store_const",
        const="",
        help="do not skip any directories",
    )
    parser.add_argument(
        "-e",
        "--skip-exts",
        default=".pyc,.pyo,.so,.o,.a,.tgz,.tar.gz,.rar,.zip,~,#,.bak,.png,.jpg,.gif,.bmp,.tif,.tiff,.pyd,.dll,.exe,.obj,.lib,.class",  # noqa: E501
        help="comma-separated list of file extensions to skip [default=%(default)r]",
    )
    parser.add_argument(
        "-E",
        "--no-skip-exts",
        dest="skip_exts",
        action="store_const",
        const="",
        help="do not skip any file extensions",
    )
    parser.add_argument(
        "--no-follow",
        action="store_false",
        dest="follow_symlinks",
        default=False,
        help=deprecate_option("do not follow symlinks to directories and files [DEPRECATED]"),
    )
    parser.add_argument(
        "--follow",
        action="store_true",
        dest="follow_symlinks",
        help="follow symlinks to directories and files",
    )
    parser.add_argument(
        "-f",
        "--files-from-file",
        metavar="FILE",
        help="read files to search from a file, one per line; - for stdin",
    )
    parser.add_argument(
        "-0",
        "--null-separated",
        action="store_true",
        help="filenames specified in --files-from-file are separated by NULs",
    )
    parser.add_argument("--sys-path", action="store_true", help="search the directories on sys.path")
    parser.add_argument(
        "--no-ignore",
        action="store_false",
        dest="respect_ignore_files",
        default=True,
        help="do not honor .gitignore/.ignore/.hgignore files",
    )
    parser.add_argument(
        "-J",
        "--jobs",
        type=int,
        default=0,
        help="number of files to search in parallel [default: number of CPUs; 1 disables]",
    )

    parser.add_argument(
        "-x",
        "--encoding",
        default=sys.stdout.encoding,
        help="Encoding from which to open the included files from in order for the regex"
        " and the stdout output to work properly. Default to your terminal output encoding.",
    )
    parser.add_argument("regex", help="the regular expression to search for")
    parser.add_argument("files", nargs="*", help="the files to search")

    return parser


def get_grin_config(argv: list[str] | None = None) -> GrinOptions:
    if argv is None:
        # Look at the GRIN_ARGS environment variable for more arguments.
        env_args = shlex.split(os.getenv("GRIN_ARGS", ""))
        argv = [sys.argv[0]] + env_args + sys.argv[1:]
    parser = get_grin_arg_parser()
    args = parser.parse_args(argv[1:])
    use_term_color = not args.no_color and sys.stdout.isatty() and (os.environ.get("TERM") != "dumb")

    # handle deprecated --{no,use,force}-color options
    isatty = sys.stdout.isatty() and (os.environ.get("TERM") != "dumb")
    if "--no-color" in argv or "--use-color" in argv or "--force-color" in argv:
        args.use_color = args.force_color or (not args.no_color and isatty)
    else:
        args.use_color = (args.color == "auto" and isatty) or args.color == "always"

    return GrinOptions(
        before_context=args.context if args.context is not None else args.before_context,
        after_context=args.context if args.context is not None else args.after_context,
        use_color=args.force_color or use_term_color,
        show_line_numbers=args.show_line_numbers,
        show_match=args.show_match,
        show_filename=args.show_filename,
        show_emacs=args.show_emacs,
        skip_hidden_dirs=args.skip_hidden_dirs,
        skip_hidden_files=args.skip_hidden_files,
        skip_backup_files=args.skip_backup_files,
        skip_dirs=set([x for x in args.skip_dirs.split(",") if x]),
        skip_exts=set([x for x in args.skip_exts.split(",") if x]),
        skip_symlink_files=not args.follow_symlinks,
        skip_symlink_dirs=not args.follow_symlinks,
        re_flags=args.re_flags,
        regex=args.regex,
        files=args.files,
        files_from_file=args.files_from_file,
        null_separated=args.null_separated,
        include=args.include,
        sys_path=args.sys_path,
        respect_ignore_files=args.respect_ignore_files,
        jobs=args.jobs,
    )


def main(argv: list[str] | None = None) -> None:
    try:
        options = get_grin_config(argv)
        regex = get_regex(options)
        g = GrepText(regex, options)

        # sniff_contents=False: files are classified (binary/gzip) and grepped
        # in a single open by grep_path, instead of opening once to classify and
        # again to read.
        filenames = (filename for filename, _kind in get_filenames(options, sniff_contents=False))
        # parallel_grep greps files concurrently (processes on a standard build,
        # threads on a free-threaded one) while preserving the sorted-filename
        # order, so the output is identical to a sequential run.
        for report in parallel_grep(g, options, filenames, options.jobs):
            sys.stdout.write(report)
    except KeyboardInterrupt:
        raise SystemExit(0)
    except IOError as e:
        if "Broken pipe" in str(e):
            # The user is probably piping to a pager like less(1) and has exited
            # it. Just exit.
            raise SystemExit(0)
        raise
