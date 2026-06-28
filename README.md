# grin

*this is a port of original grin to python3*

I wrote grin to help me search directories full of source code. The venerable
GNU [grep] and [find] are great tools, but they fall just a little short for my
normal use cases.

The main problem I had with GNU [grep] is that I had no way to exclude certain
directories that I knew had nothing of interest for me, like .svn/, CVS/ and
build/. The results from those directories obscured the results I was actually
interested in. There are tools like [ack], which skip these directories, but
[ack] also only grepped files with extensions that it knew about. Furthermore,
it had not implemented the context lines feature, which I had grown accustomed
to. Recent development has added these features, but I had already released grin
by the time I found out.

One can construct a GNU [find] command that will exclude .svn/ and the rest, but
the only reliable way I am aware of runs [grep] on each file independently. The
startup cost of invoking many separate [grep] processes is relatively large.

Also, I was bored. It seems to be catching. Perl has [ack], Ruby has [rak], and
now Python has grin.

I wrote grin to get exactly the features I wanted:

* Recurse directories by default.
* Do not go into directories with specified names.
* Do not search files with specified extensions.
* Be able to show context lines before and after matched lines.
* Python regex syntax (one can quibble as to whether this is a feature or my
  laziness for using the regex library provided with my implementation
  language, but as a Python programmer, this is the syntax I am most familiar
  with).
* Unless suppressed via a command line option, display the filename regardless
  of the number of files.
* Accept a file (or stdin) with a list of newline-separated filenames. This
  allows one to use [find] to feed grin a list of filenames which might have
  embedded spaces quite easily.
* Grep through gzipped text files.
* Be useful as a library to build custom tools quickly.

I have also exposed the directory recursion logic as the command-line tool
"grind" in homage to [find]. It will recurse through directories matching a glob
pattern to file names and printing out the matches. It shares the directory and
file extension skipping settings that grin uses.

For configuration, you can specify the environment variables GRIN_ARGS and
GRIND_ARGS. These should just contain command-line options of their respective
programs. These will be prepended to the command-line arguments actually given.
Options given later will override options given earlier, so all options
explicitly in the command-line will override those in the environment variable.
For example, if I want to default to two lines of context and no skipped
directories, I would have this line in my bashrc:

```bash
export GRIN_ARGS="-C 2 --no-skip-dirs"
```

## Installation

Install using [pip]:

```bash
$ python3 -m pip install grin3
```

Running the tests:

```
$ python3 -m unittest discover tests
----------------------------------------------------------------------
Ran 50 tests in 0.010s

OK
```

There is one little tweak to the installation that you may want to consider. By
default, setuptools installs scripts indirectly; the scripts installed to
$prefix/bin or Python3x\Scripts use setuptools' pkg_resources module to load
the exact version of grin egg that installed the script, then runs the script's
main() function. This is not usually a bad feature, but it can add substantial
startup overhead for a small command-line utility like grin. If you want the
response of grin to be snappier, I recommend installing custom scripts that just
import the grin module and run the appropriate main() function. See the files
examples/grin and examples/grind for examples.

## Using grin

To recursively search the current directory for a regex:

```bash
$ grin some_regex
```

To search an explicit set of files:

```bash
$ grin some_regex file1.txt path/to/file2.txt
```

To recursively search an explicit set of directories:

```bash
$ grin some_regex dir1/ dir2/
```

To search data piped to stdin:

```bash
$ cat somefile | grin some_regex -
```

To make the regex case-insensitive:

```bash
$ grin -i some_regex
```

To search for a fixed-string pattern containing regex metacharacters
without having to manually escape them:

```bash
$ grin -F '[string_with_regex_metachars('
```

By default, grin uses Unicode definitions of digits (\d,\D), word boundaries
(\b,\B), whitespace (\s,\S), etc. To force ASCII-only interpretation of these
character classes:

```bash
$ grin -a pattern
```

To search for a pattern that begins and ends on a word boundary (no partial-word
matches):

```bash
$ grin -w myword
```

To output 2 lines of context before, after, or both before and after the
matches:

```bash
$ grin -B 2 some_regex
$ grin -A 2 some_regex
$ grin -C 2 some_regex
```

To only search Python .py files:

```bash
$ grin -I "*.py" some_regex
```

To suppress the line numbers which are printed by default:

```bash
$ grin -N some_regex
```

To just show the names of the files that contain matches rather than the matches
themselves:

```bash
$ grin -l some_regex
```

To suppress the use of color highlighting:

```bash
# Note that grin does its best to only use color when it detects that it is
# outputting to a real terminal. If the output is being piped to a file or
# a pager, then no color will be used.
$ grin --color no some_regex
```

To force the use of color highlighting when piping the output to something that
is capable of understanding ANSI color escapes:

```bash
$ grin --color always some_regex | less -R
```

To avoid recursing into directories named either CVS or RCS:

```bash
$ grin -d CVS,RCS some_regex
```

By default grin skips a large number of files. To suppress all of this behavior
and search everything:

```bash
$ grin -sbSDE some_regex
```

To search for files newer than some_file.txt:

```bash
# If no subdirectory or file in the list contains whitespace:
$ grin some_regex `find . -newer some_file.txt`

# If a subdirectory or file in the list may contain whitespace:
$ find . -newer some_file.txt | grin -f - some_regex
```

## Ignore files

By default grin (and grind) honor ignore files found while walking a directory:

* `.gitignore` and `.ignore` (gitwildmatch syntax; `.ignore` takes precedence).
  The `.gitignore` syntax also covers Jujutsu and Sapling, which read the same
  files.
* `.hgignore` (Mercurial; `syntax: glob`/`syntax: regexp` sections).

It also honors each VCS's per-repository and user-global excludes, the same way
`git`/`hg` combine them (in-tree files win over per-repo excludes, which win
over global):

* git — `<repo>/.git/info/exclude` and `core.excludesFile` from your git config
  (default `$XDG_CONFIG_HOME/git/ignore`).
* hg — the `[ui] ignore`/`ignore.*` files named in `<repo>/.hg/hgrc` and in your
  global `hgrc`.

Disable all of this and search everything the other rules allow with
`--no-ignore`:

```bash
$ grin --no-ignore some_regex
```

Ignore files are read only at and below the directories being searched: grin
does not walk *up* to a repository root above the search root, so a repo's
per-repo excludes apply only when its root is at or below where the search
starts. Paths given explicitly on the command line are always searched, never
ignored.

### Faster ignore matching (optional)

Ignore-file matching is pure Python by default. For an extra speedup on large
trees with many ignore rules, install the optional `re2` extra, which pulls in
[`google-re2`]; [`pathspec`] then uses it automatically:

```bash
$ python3 -m pip install "grin3[re2]"
```

This is entirely optional — without it grin uses pathspec's built-in pure-Python
matcher. Note that `google-re2` is a compiled package and currently ships no
free-threaded wheels, so the extra may not install on a free-threaded interpreter;
the pure-Python matcher is used there.

## Parallelism

grin searches files in parallel by default, using one worker per CPU. The output
order is unchanged (still sorted by filename). Control the worker count with
`-j`/`--jobs`:

```bash
$ grin -j4 some_regex      # four workers
$ grin -j1 some_regex      # sequential
```

## Using grind

To find files matching the glob "foo\*.py" in this directory or any subdirectory
using same the default rules as grin:

```bash
$ grind "foo*.py"
```

To suppress all of the default rules and not skip any files or directories while
searching:

```bash
$ grind -sbSDE "foo*.py"
```

To find all files that are not skipped by the default rules:

```bash
$ grind
```

To start the search in a particular set of directories instead of the current
one (not the -- separator):

```bash
$ grind --dirs thisdir that/dir -- "foo*.py"
```

## Using grin as a Library

One of the goals I had when writing grin was to be able to use it as a library
to write custom tools. You can see one example that I quickly hacked up in
examples/grinimports.py . It reuses almost all of grin's infrastructure, except
that it preprocesses Python files to extract and normalize just the import
statements. This lets you conveniently and robustly search for import
statements. Look at "grinimports.py --help" for more information.

examples/grinpython.py allows you to search through Python files and specify
whether you want to search through actual Python code, comments or string
literals in any combination. For example:

```
$ grinpython.py -i --strings grep grin.py
grin.py:
  188 :     """ Grep a single file for a regex by iterating over the lines in a file.
  292 :         """ Do a full grep.
...

$ grinpython.py -i --comments grep grin.py
grin.py:
  979 :     # something we want to grep.

$ grinpython.py -i --python-code grep grin.py
grin.py:
  187 : class GrepText:
  291 :     def do_grep(self, fp):
...
```

Similarly, it should be straightforward to write small tools like this which
extract and search text metadata from binary files.

## Development, bugs and such

The source code is managed with mercurial and was hosted on bitbucket,
now it is waiting for https://foss.heptapod.net/ repository,
and it is available via git mirrors on

* https://github.com/rsalmaso/grin3
* https://gitlab.com/rsalmaso/grin3

You are free to open a PR/MR/Bug where you want.

The source code is linted and formatted with [ruff].

## Testing

### tests

Running unittests:

```
$ python3 -m unittest discover tests
----------------------------------------------------------------------
Ran 50 tests in 0.010s

OK
```

### tox

Run all tests in dedicated virtualenvs, and check code style. The `tox-uv`
plugin provisions the interpreters (including the Python 3.15 beta) via uv:

```bash
$ uv run --group dev tox
```

To run the suite against a single interpreter, e.g. the 3.15 beta:

```bash
$ uv run --python 3.15 -m unittest discover tests
```

## To Do

* Figure out the story for grepping UTF-8, UTF-16 and UTF-32 Unicode text files.

[grep]: http://www.gnu.org/software/grep/
[ack]: http://search.cpan.org/~petdance/ack/ack
[rak]: http://rak.rubyforge.org/
[find]: http://www.gnu.org/software/findutils/
[pip]: https://pip.pypa.io/en/stable/
[ruff]: https://docs.astral.sh/ruff/
[pathspec]: https://pypi.org/project/pathspec/
[google-re2]: https://pypi.org/project/google-re2/
