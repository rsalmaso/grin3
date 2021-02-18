#!/usr/bin/env python3
"""
Transform Python files into normalized import statements for grepping.
"""

import argparse
import ast
from io import StringIO
import sys

import grin

__version__ = "1.2"


def normalize_from(node: ast.ImportFrom) -> list[str]:
    """
    Return a list of strings of Python 'from' statements, one import on each line.
    """
    statements = []
    module = "." * node.level + (node.module or "")
    for alias in node.names:
        line = "from %s import %s" % (module, alias.name)
        if alias.asname is not None:
            line += " as %s" % alias.asname
        line += "\n"
        statements.append(line)
    return statements


def normalize_import(node: ast.Import) -> list[str]:
    """
    Return a list of strings of Python 'import' statements, one import on each line.
    """
    statements = []
    for alias in node.names:
        line = "import %s" % alias.name
        if alias.asname is not None:
            line += " as %s" % alias.asname
        line += "\n"
        statements.append(line)
    return statements


class ImportPuller(ast.NodeVisitor):
    """
    Extract import statements from an AST.
    """

    def __init__(self) -> None:
        self.statements: list[str] = []

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self.statements.extend(normalize_from(node))

    def visit_Import(self, node: ast.Import) -> None:
        self.statements.extend(normalize_import(node))

    def as_string(self) -> str:
        """
        Concatenate all of the 'import' and 'from' statements.
        """
        return "".join(self.statements)


def normalize_file(filename: str, *args: object) -> StringIO:
    """
    Import-normalize a file.

    If the file is not parseable, an empty filelike object will be returned.
    """
    try:
        with open(filename, "rb") as f:
            tree = ast.parse(f.read(), filename=filename)
    except Exception:
        return StringIO("")
    ip = ImportPuller()
    ip.visit(tree)
    return StringIO(ip.as_string())


def get_grinimports_arg_parser(parser: argparse.ArgumentParser | None = None) -> argparse.ArgumentParser:
    """
    Create the command-line parser.
    """
    parser = grin.get_grin_arg_parser(parser)
    parser.set_defaults(include="*.py")
    parser.description = "Extract, normalize and search import statements from Python files."
    parser.epilog = """
For example, if I have a file example.py with a bunch of imports:

    $ cat example.py
    import foo
    import foo.baz as blah
    from foo import bar, baz as bat

    def somefunction():
        "Do something to foo.baz"
        import from_inside.function

We can grep for 'import' in order to get all of the import statements:

    $ grinimports.py import example.py
    example.py:
        1 : import foo
        2 : import foo.baz as blah
        3 : from foo import bar
        4 : from foo import baz as bat
        5 : import from_inside.function

If we just want to find imports of foo.baz, we can do this:

    $ grinimports.py "import foo\\.baz|from foo import baz" example.py
    example.py:
        2 : import foo.baz as blah
        4 : from foo import baz as bat

A typical grep (or grin) cannot find all of these in the original files because
the import statements are not normalized.

    $ grin "foo\\.baz|from foo import baz" example.py
    example.py:
        2 : import foo.baz as blah
        6 :     "Do something to foo.baz"
"""
    for action in parser._actions:
        if hasattr(action, "version"):
            action.version = "grinpython %s" % __version__

    return parser


def grinimports_main(argv: list[str] | None = None) -> None:
    options = grin.grin.get_grin_config(argv)
    options.include = "*.py"

    regex = grin.get_regex(options)
    g = grin.GrepText(regex, options)
    for filename, kind in grin.get_filenames(options):
        if kind == "text":
            # Ignore gzipped files.
            report = g.grep_a_file(filename, opener=normalize_file)  # type: ignore[arg-type]
            sys.stdout.write(report)


if __name__ == "__main__":
    grinimports_main()
