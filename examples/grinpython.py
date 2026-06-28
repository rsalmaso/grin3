#!/usr/bin/env python3
"""
Transform Python code by omitting strings, comments, and/or code.
"""

import argparse
from dataclasses import dataclass, field
from io import StringIO
import os
import shlex
import string
import sys
import tokenize
from typing import IO

import grin

__version__ = "1.2"


@dataclass
class Transformer:
    """Transform Python files to remove certain features."""

    python_code: bool  # Keep code.
    comments: bool  # Keep comments.
    strings: bool  # Keep strings.
    # A table for the translate() function that replaces all non-whitespace
    # characters with spaces.
    space_table: str = field(init=False)

    def __post_init__(self) -> None:
        table = [" "] * 256
        for s in string.whitespace:
            table[ord(s)] = s
        self.space_table = "".join(table)

    def keep_token(self, kind: int) -> bool:
        """
        Return True if we should keep the token in the output.
        """
        if kind in (tokenize.NL, tokenize.NEWLINE):
            return True
        elif kind == tokenize.COMMENT:
            return self.comments
        elif kind == tokenize.STRING:
            return self.strings
        else:
            return self.python_code

    def replace_with_spaces(self, s: str) -> str:
        """
        Replace all non-newline characters in a string with spaces.
        """
        return s.translate(self.space_table)

    def __call__(self, filename: str, mode: str = "rb") -> IO[str]:
        """
        Open a file and convert it to a filelike object with transformed
        contents.

        ``mode`` is ignored: GrepText opens files in binary ("rb"), but
        tokenize.generate_tokens() needs text, so we always open with
        tokenize.open() (which honors the source's PEP 263 encoding cookie).
        The resulting StringIO of text flows through GrepText unchanged
        (utils.to_str passes str through).
        """
        g: StringIO = StringIO()
        f: IO[str] = tokenize.open(filename)
        try:
            gen = tokenize.generate_tokens(f.readline)
            old_end = (1, 0)
            for kind, token, start, end, _line in gen:
                if old_end[0] == start[0]:
                    dx = start[1] - old_end[1]
                else:
                    dx = start[1]
                # Put in any omitted whitespace.
                g.write(" " * dx)
                old_end = end
                if not self.keep_token(kind):
                    token = self.replace_with_spaces(token)
                g.write(token)
        finally:
            f.close()
        # Seek back to the beginning of the file.
        g.seek(0, 0)
        return g


def get_grinpython_arg_parser(parser: argparse.ArgumentParser | None = None) -> argparse.ArgumentParser:
    """Create the command-line parser."""
    parser = grin.get_grin_arg_parser(parser)
    parser.set_defaults(include="*.py")
    parser.description = "Search Python code with strings, comments, and/or code removed."
    for action in parser._actions:
        if hasattr(action, "version"):
            action.version = "grinpython %s" % __version__

    group = parser.add_argument_group("Code Transformation")
    group.add_argument(
        "-p",
        "--python-code",
        action="store_true",
        help="Keep non-string, non-comment Python code.",
    )
    group.add_argument("-c", "--comments", action="store_true", help="Keep Python comments.")
    group.add_argument(
        "-t",
        "--strings",
        action="store_true",
        help="Keep Python strings, especially docstrings.",
    )
    return parser


@dataclass
class GrinpythonOptions(grin.options.Options):
    python_code: bool = False
    comments: bool = False
    strings: bool = False


def get_grinpython_config(argv: list[str] | None = None) -> GrinpythonOptions:
    if argv is None:
        # Look at the GRIN_ARGS environment variable for more arguments.
        env_args = shlex.split(os.getenv("GRIN_ARGS", ""))
        argv = [sys.argv[0]] + env_args + sys.argv[1:]
    parser = get_grinpython_arg_parser()
    args = parser.parse_args(argv[1:])
    _isatty = not args.no_color and sys.stdout.isatty() and (os.environ.get("TERM") != "dumb")
    options = GrinpythonOptions(
        before_context=args.context if args.context is not None else 0,
        after_context=args.context if args.context is not None else 0,
        use_color=args.force_color or _isatty,
        encoding=args.encoding,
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
        python_code=args.python_code,
        comments=args.comments,
        strings=args.strings,
    )
    return options


def main(argv: list[str] | None = None) -> None:
    options = get_grinpython_config(argv)
    xform = Transformer(python_code=options.python_code, comments=options.comments, strings=options.strings)

    regex = grin.get_regex(options)
    g = grin.GrepText(regex, options)
    for filename, kind in grin.get_filenames(options):
        if kind == "text":
            # Ignore gzipped files.
            report = g.grep_a_file(filename, opener=xform)  # type: ignore
            sys.stdout.write(report)


if __name__ == "__main__":
    main()
