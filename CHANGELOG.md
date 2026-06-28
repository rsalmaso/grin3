# Changelog

## dev

* modernize project setup/configuration
* drop vagrant support
* require Python >= 3.10
* switch to ruff (replaces black/isort/flake8)
* add mypy config and tox env
* add type hints (mypy strict)
* port grinimports example from compiler (py2) to ast (py3)
* skip .git and more VCS dirs by default (.git, .jj, .sl, .pijul, _darcs, SCCS)
* honor .gitignore/.ignore/.hgignore by default (--no-ignore to disable)
  also honor per-repo and user-global VCS excludes: git .git/info/exclude and core.excludesFile, hg .hg/hgrc and global hgrc [ui] ignore
* speed up walking: one open per file (classify while grepping) and no per-entry path resolution
* search files in parallel by default (-j/--jobs, 1 to disable); processes on standard CPython, threads on free-threaded builds
* skip (instead of crashing on) paths with an embedded NUL while walking
* expand the test suite (grind, colors, datablock, utils, CLI) and add a coverage tox env

## 2.6.1

* detect bad gzip files (thanks Charles Cazabon)

## 2.6.0

* add support for Python 3.10
* add support for Python 3.11

## 2.5.0

* add -a/--ascii option (thanks Charles Cazabon)
* add -w/--word-regexp option (thanks Charles Cazabon)

## 2.4.1

* minor code tweaks

## 2.4.0

grin 2.4.X will be a deprecation release(s) where many options and code will be
deprecated and hidden by default (their usage will be under --help-verbose cli
flag)

* remove deprecated grin.default_options, use grin.Options() instead
* deprecate --[no-]skip-backup-files options, use --skip-exts instead
* deprecate --with-filename option (as it is the default option)
* deprecate --without-filename option as an alias for --no-filename option
* deprecate --line-number option (as it is the default option)
* deprecate --skip-hidden-dirs option (as it is the default option)
* deprecate --no-follow option (as it is the default option)
* deprecate --skip-hidden-files option (as it is the default option)
* add --color {auto,no,always} option
* deprecate --no-color, --force-color and --use-color options, use --color option instead

## 2.3.1

* correct default Options.re_flags value

## 2.3.0

* add -F/--fixed-string option (thanks Charles Cazabon)

## 2.2.1

* fix missing grind argument

## 2.2.0

* support for python3.9
* support for pypy3
* add -x, --encoding option (defaults to terminal output encoding)

## 2.1.0

* speedup file access
* default_options is now an object
* exclude by default node_modules,.class,target directories
* support for stable python3.8

## 2.0.2

* fix encoding

## 2.0.1

* fix setup and wheel build
* update docs

## 2.0.0

* refactor code into a module
* refactor test code from nose to unittest
* add Vagrant configuration
* add tox support
* adopt black formatter
* removed TypeError
* drop python3.4 support
* added support for python3.7 and python3.8 (dev)

## 1.2.3

* removed UnicodeDecodeError

## 1.2.2

python3 only port.

* python3 support added.
* python2 support dropped.

## 1.2.1

* Windows defaults to not coloring the output. (Paul Pelzl)
* Fix the reading of gzip files. (Brandon Craig Rhodes)
* Quit gracefully when piping to a program that exits prematurely. (Brandon Craig Rhodes)
* Sort the basenames of files during traversal in order to maintain a repeatable ordering. (Brandon Craig Rhodes)
