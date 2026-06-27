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

import gzip
from io import BytesIO, StringIO
import os
import re
from tempfile import TemporaryDirectory
from unittest import mock, TestCase

import grin
import grin.main
from grin.main import BlockContextType


def make_regex(
    regex: str,
    *,
    re_flags: list[re.RegexFlag] | None = None,
    fixed_string: bool = False,
    word_regexp: bool = False,
) -> re.Pattern[str]:
    options = grin.Options(
        regex=regex,
        re_flags=re_flags if re_flags is not None else [],
        fixed_string=fixed_string,
        word_regexp=word_regexp,
    )
    return grin.utils.get_regex(options)


all_foo = b"""foo
foo
foo
foo
foo
"""
first_foo = b"""foo
bar
bar
bar
bar
"""
last_foo = b"""bar
bar
bar
bar
foo
"""
second_foo = b"""bar
foo
bar
bar
bar
"""
second_last_foo = b"""bar
bar
bar
foo
bar
"""
middle_foo = b"""bar
bar
foo
bar
bar
"""
small_gap = b"""bar
bar
foo
bar
foo
bar
bar
"""
no_eol = b"foo"
middle_of_line = b"""bar
bar
barfoobar
bar
bar
"""
utf_8_foo = "Rémy\n".encode("utf8")
latin_1_foo = "Rémy\n".encode("latin1")
regex_metachar_foo = b"""bar
bar
def foo(...):
bar
foo
bar
bar
"""
unicode_digits = b"""This contains
an Arabic-Indic digit \xd9\xa2 on the
second line.
"""
word_boundaries = b"""bar
This is a test.
baz
"""
gzip_text = b"""
owners
abhorring
topics
related
ailments
vulgarized
infestation
predilection
accentuates
noised
Pueblo
enthroning
glazing
Britannica
partakes
openings
entraps
differ
covenanted
yipping
demerits
float
Albany
convulsing
appeal
MacArthur
hallelujahs
mismatch
willing
graveling
disestablishes
niches
Noyce
legacies
strapless
sweetly
readmit
wonted
repetitious
garotted
coccis
Sakharov
conservatories
expectorants
hotels
roadworthy
wiretap
umbilicus
Jermaine
Tagus
gash
superstition
vocalist
imminence
herbage
scalping
priggish
upholstering
woozy
advisers
stereoscopes
indefensible
"""
gzip_buffer = BytesIO()
gzip_file = gzip.GzipFile("not-a-real-file.gz", "wb", fileobj=gzip_buffer)
gzip_file.write(gzip_text)
gzip_file.close()
gzip_text_compressed = gzip_buffer.getvalue()
gzip_text_compressed_trailing_garbage = gzip_text_compressed + b"\narborist\ncompetitive\n"


class GrepTestCase(TestCase):
    def test_non_ascii(self) -> None:
        non_ascii = grin.GrepText(re.compile("é"))
        self.assertEqual(
            non_ascii.do_grep(BytesIO(utf_8_foo), encoding="utf8"),
            [(0, 0, "Rémy\n", [(1, 2)])],
        )
        self.assertEqual(
            non_ascii.do_grep(BytesIO(latin_1_foo), encoding="latin1"),
            [(0, 0, "Rémy\n", [(1, 2)])],
        )

        self.assertEqual(non_ascii.do_grep(BytesIO(utf_8_foo), encoding="latin1"), [])

        # Fallback to latin1
        self.assertEqual(
            non_ascii.do_grep(BytesIO(latin_1_foo), encoding="utf8"),
            [(0, 0, "Rémy\n", [(1, 2)])],
        )

    def test_basic_defaults(self) -> None:
        # Test the basic defaults, no context.
        gt_default = grin.GrepText(re.compile("foo"))
        self.assertEqual(
            gt_default.do_grep(BytesIO(all_foo)),
            [
                (0, 0, "foo\n", [(0, 3)]),
                (1, 0, "foo\n", [(0, 3)]),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 0, "foo\n", [(0, 3)]),
                (4, 0, "foo\n", [(0, 3)]),
            ],
        )
        self.assertEqual(gt_default.do_grep(BytesIO(first_foo)), [(0, 0, "foo\n", [(0, 3)])])
        self.assertEqual(gt_default.do_grep(BytesIO(last_foo)), [(4, 0, "foo\n", [(0, 3)])])
        self.assertEqual(gt_default.do_grep(BytesIO(second_foo)), [(1, 0, "foo\n", [(0, 3)])])
        self.assertEqual(gt_default.do_grep(BytesIO(second_last_foo)), [(3, 0, "foo\n", [(0, 3)])])
        self.assertEqual(gt_default.do_grep(BytesIO(middle_foo)), [(2, 0, "foo\n", [(0, 3)])])
        self.assertEqual(
            gt_default.do_grep(BytesIO(small_gap)),
            [(2, 0, "foo\n", [(0, 3)]), (4, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(gt_default.do_grep(BytesIO(no_eol)), [(0, 0, "foo", [(0, 3)])])
        self.assertEqual(
            gt_default.do_grep(BytesIO(middle_of_line)),
            [(2, 0, "barfoobar\n", [(3, 6)])],
        )

    def test_symmetric_one_line_context(self) -> None:
        # Symmetric 1-line context.

        gt_context_1 = grin.GrepText(re.compile("foo"), options=grin.Options(before_context=1, after_context=1))
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(all_foo)),
            [
                (0, 0, "foo\n", [(0, 3)]),
                (1, 0, "foo\n", [(0, 3)]),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 0, "foo\n", [(0, 3)]),
                (4, 0, "foo\n", [(0, 3)]),
            ],
        )
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(first_foo)),
            [(0, 0, "foo\n", [(0, 3)]), (1, 1, "bar\n", None)],
            # [(1, 0, "foo\n", [(0, 3)]), (2, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(last_foo)),
            [(3, -1, "bar\n", None), (4, 0, "foo\n", [(0, 3)])],
            # [(4, -1, "bar\n", None), (5, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(second_foo)),
            [(0, -1, "bar\n", None), (1, 0, "foo\n", [(0, 3)]), (2, 1, "bar\n", None)],
            # [(1, -1, "bar\n", None), (2, 0, "foo\n", [(0, 3)]), (3, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(second_last_foo)),
            [(2, -1, "bar\n", None), (3, 0, "foo\n", [(0, 3)]), (4, 1, "bar\n", None)],
            # [(3, -1, "bar\n", None), (4, 0, "foo\n", [(0, 3)]), (5, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(middle_foo)),
            [(1, -1, "bar\n", None), (2, 0, "foo\n", [(0, 3)]), (3, 1, "bar\n", None)],
            # [(2, -1, "bar\n", None), (3, 0, "foo\n", [(0, 3)]), (4, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(small_gap)),
            [
                (1, -1, "bar\n", None),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 1, "bar\n", None),
                (4, 0, "foo\n", [(0, 3)]),
                (5, 1, "bar\n", None),
            ],
        )
        self.assertEqual(gt_context_1.do_grep(BytesIO(no_eol)), [(0, 0, "foo", [(0, 3)])])
        self.assertEqual(
            gt_context_1.do_grep(BytesIO(middle_of_line)),
            [(1, -1, "bar\n", None), (2, 0, "barfoobar\n", [(3, 6)]), (3, 1, "bar\n", None)],
        )

    def test_symmetric_two_line_context(self) -> None:
        # Symmetric 2-line context.

        gt_context_2 = grin.GrepText(re.compile("foo"), options=grin.Options(before_context=2, after_context=2))
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(all_foo)),
            [
                (0, 0, "foo\n", [(0, 3)]),
                (1, 0, "foo\n", [(0, 3)]),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 0, "foo\n", [(0, 3)]),
                (4, 0, "foo\n", [(0, 3)]),
            ],
        )
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(first_foo)),
            [(0, 0, "foo\n", [(0, 3)]), (1, 1, "bar\n", None), (2, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(last_foo)),
            [(2, -1, "bar\n", None), (3, -1, "bar\n", None), (4, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(second_foo)),
            [(0, -1, "bar\n", None), (1, 0, "foo\n", [(0, 3)]), (2, 1, "bar\n", None), (3, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(second_last_foo)),
            [(1, -1, "bar\n", None), (2, -1, "bar\n", None), (3, 0, "foo\n", [(0, 3)]), (4, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(middle_foo)),
            [
                (0, -1, "bar\n", None),
                (1, -1, "bar\n", None),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 1, "bar\n", None),
                (4, 1, "bar\n", None),
            ],
        )
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(small_gap)),
            [
                (0, -1, "bar\n", None),
                (1, -1, "bar\n", None),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 1, "bar\n", None),
                (4, 0, "foo\n", [(0, 3)]),
                (5, 1, "bar\n", None),
                (6, 1, "bar\n", None),
            ],
        )
        self.assertEqual(gt_context_2.do_grep(BytesIO(no_eol)), [(0, 0, "foo", [(0, 3)])])
        self.assertEqual(
            gt_context_2.do_grep(BytesIO(middle_of_line)),
            [
                (0, -1, "bar\n", None),
                (1, -1, "bar\n", None),
                (2, 0, "barfoobar\n", [(3, 6)]),
                (3, 1, "bar\n", None),
                (4, 1, "bar\n", None),
            ],
        )

    def test_one_line_before_no_lines_after(self) -> None:
        # 1 line of before-context, no lines after.

        gt_before_context_1 = grin.GrepText(re.compile("foo"), options=grin.Options(before_context=1, after_context=0))
        self.assertEqual(
            gt_before_context_1.do_grep(BytesIO(all_foo)),
            [
                (0, 0, "foo\n", [(0, 3)]),
                (1, 0, "foo\n", [(0, 3)]),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 0, "foo\n", [(0, 3)]),
                (4, 0, "foo\n", [(0, 3)]),
            ],
        )
        self.assertEqual(gt_before_context_1.do_grep(BytesIO(first_foo)), [(0, 0, "foo\n", [(0, 3)])])
        self.assertEqual(
            gt_before_context_1.do_grep(BytesIO(last_foo)),
            [(3, -1, "bar\n", None), (4, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(
            gt_before_context_1.do_grep(BytesIO(second_foo)),
            [(0, -1, "bar\n", None), (1, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(
            gt_before_context_1.do_grep(BytesIO(second_last_foo)),
            [(2, -1, "bar\n", None), (3, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(
            gt_before_context_1.do_grep(BytesIO(middle_foo)),
            [(1, -1, "bar\n", None), (2, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(
            gt_before_context_1.do_grep(BytesIO(small_gap)),
            [(1, -1, "bar\n", None), (2, 0, "foo\n", [(0, 3)]), (3, -1, "bar\n", None), (4, 0, "foo\n", [(0, 3)])],
        )
        self.assertEqual(gt_before_context_1.do_grep(BytesIO(no_eol)), [(0, 0, "foo", [(0, 3)])])
        self.assertEqual(
            gt_before_context_1.do_grep(BytesIO(middle_of_line)),
            [(1, -1, "bar\n", None), (2, 0, "barfoobar\n", [(3, 6)])],
        )

    def test_one_line_after_context_no_lines_before(self) -> None:
        # 1 line of after-context, no lines before.

        gt_after_context_1 = grin.GrepText(re.compile("foo"), options=grin.Options(before_context=0, after_context=1))
        self.assertEqual(
            gt_after_context_1.do_grep(BytesIO(all_foo)),
            [
                (0, 0, "foo\n", [(0, 3)]),
                (1, 0, "foo\n", [(0, 3)]),
                (2, 0, "foo\n", [(0, 3)]),
                (3, 0, "foo\n", [(0, 3)]),
                (4, 0, "foo\n", [(0, 3)]),
            ],
        )
        self.assertEqual(
            gt_after_context_1.do_grep(BytesIO(first_foo)),
            [(0, 0, "foo\n", [(0, 3)]), (1, 1, "bar\n", None)],
        )
        self.assertEqual(gt_after_context_1.do_grep(BytesIO(last_foo)), [(4, 0, "foo\n", [(0, 3)])])
        self.assertEqual(
            gt_after_context_1.do_grep(BytesIO(second_foo)),
            [(1, 0, "foo\n", [(0, 3)]), (2, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_after_context_1.do_grep(BytesIO(second_last_foo)),
            [(3, 0, "foo\n", [(0, 3)]), (4, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_after_context_1.do_grep(BytesIO(middle_foo)),
            [(2, 0, "foo\n", [(0, 3)]), (3, 1, "bar\n", None)],
        )
        self.assertEqual(
            gt_after_context_1.do_grep(BytesIO(small_gap)),
            [(2, 0, "foo\n", [(0, 3)]), (3, 1, "bar\n", None), (4, 0, "foo\n", [(0, 3)]), (5, 1, "bar\n", None)],
        )
        self.assertEqual(gt_after_context_1.do_grep(BytesIO(no_eol)), [(0, 0, "foo", [(0, 3)])])
        self.assertEqual(
            gt_after_context_1.do_grep(BytesIO(middle_of_line)),
            [(2, 0, "barfoobar\n", [(3, 6)]), (3, 1, "bar\n", None)],
        )

    def test_fixed_string_option(self) -> None:
        # -F/--fixed-string works with unescaped regex metachars

        regex_with_metachars = grin.GrepText(make_regex("foo(", fixed_string=True))
        self.assertEqual(
            regex_with_metachars.do_grep(BytesIO(regex_metachar_foo)),
            [(2, 0, "def foo(...):\n", [(4, 8)])],
        )

    def test_ascii(self) -> None:
        # -a/--ascii

        # No match when in ascii mode
        regex_unicode = grin.GrepText(make_regex(r"\d", re_flags=[re.A]))
        self.assertEqual(
            regex_unicode.do_grep(BytesIO(unicode_digits)),
            [],
        )
        # [(1, 0, 'an Arabic-Indic digit ٢ on the\n', [(22, 23)])]

        # Unicode (default)
        regex_unicode = grin.GrepText(make_regex(r"\d"))
        self.assertEqual(
            regex_unicode.do_grep(BytesIO(unicode_digits)),
            [(1, 0, "an Arabic-Indic digit ٢ on the\n", [(22, 23)])],
        )

    def test_word_match_option(self) -> None:
        # -w/--word-regexp

        # Not a word-match
        regex_on_word_boundaries = grin.GrepText(make_regex("tes", word_regexp=True))
        self.assertEqual(
            regex_on_word_boundaries.do_grep(BytesIO(word_boundaries)),
            [],
        )

        # Word-match
        regex_on_word_boundaries = grin.GrepText(make_regex("test", word_regexp=True))
        self.assertEqual(
            regex_on_word_boundaries.do_grep(BytesIO(word_boundaries)),
            [(1, 0, "This is a test.\n", [(10, 14)])],
        )

    def test_gzip(self) -> None:
        # Test finding matches in a gzip file actually works.

        # To be identified as a gzip file, it has to be passed in as an actual
        # instance of that, rather than just a BytesIO object.
        gzip_file = gzip.GzipFile("made-up-file.gz", mode="rb", fileobj=BytesIO(gzip_text_compressed))
        gt = grin.GrepText(re.compile("ni"))
        self.assertEqual(
            gt.do_grep(gzip_file),
            [
                (12, 0, "enthroning\n", [(6, 8)]),
                (14, 0, "Britannica\n", [(6, 8)]),
                (16, 0, "openings\n", [(3, 5)]),
                (32, 0, "niches\n", [(0, 2)]),
            ],
        )

    def test_broken_gzip(self) -> None:
        # Make sure do_grep() raises the correct exceptions when passed a broken gzip
        # file, so that it is caught in grin.main() and retried as a plaintext file.

        # Corrupt
        gzip_file = gzip.GzipFile("made-up-file.gz", mode="rb", fileobj=BytesIO(gzip_text_compressed_trailing_garbage))
        gt = grin.GrepText(re.compile("ni"))
        self.assertRaises(
            OSError,
            gt.do_grep,
            gzip_file,
        )

        # Truncated
        gzip_file = gzip.GzipFile("made-up-file.gz", mode="rb", fileobj=BytesIO(gzip_text_compressed[:-5]))
        gt = grin.GrepText(re.compile("ni"))
        self.assertRaises(
            EOFError,
            gt.do_grep,
            gzip_file,
        )

    def test_broken_gzip_plaintext(self) -> None:
        # Make sure do_grep() can find a plaintext match in a broken gzip file.

        gt = grin.GrepText(re.compile("ar"))
        self.assertEqual(gt.do_grep(BytesIO(gzip_text_compressed_trailing_garbage)), [(2, 0, "arborist\n", [(0, 2)])])


class GrepPathTestCase(TestCase):
    """grep_path opens a file once and classifies binary/gzip from the first block."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.root = self._tmp.name
        self.gt = grin.GrepText(re.compile("needle"))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write(self, name: str, data: bytes, *, gzipped: bool = False) -> str:
        path = os.path.join(self.root, name)
        if gzipped:
            with gzip.open(path, "wb") as f:
                f.write(data)
        else:
            with open(path, "wb") as f:
                f.write(data)
        return path

    def test_text_file_is_grepped(self) -> None:
        path = self._write("a.txt", b"foo\nthe needle here\nbar\n")
        self.assertIn("needle here", self.gt.grep_path(path))

    def test_text_file_without_match_is_empty(self) -> None:
        path = self._write("a.txt", b"foo\nbar\n")
        self.assertEqual(self.gt.grep_path(path), "")

    def test_binary_file_is_skipped(self) -> None:
        path = self._write("a.bin", b"junk\x00\x00needle\x00more")
        self.assertEqual(self.gt.grep_path(path), "")

    def test_gzip_text_is_grepped(self) -> None:
        path = self._write("a.gz", b"a needle in gzipped text\n", gzipped=True)
        self.assertIn("needle in gzipped text", self.gt.grep_path(path))

    def test_gzip_binary_is_skipped(self) -> None:
        path = self._write("b.gz", b"prefix\x00\x00needle\x00bytes", gzipped=True)
        self.assertEqual(self.gt.grep_path(path), "")

    def test_corrupt_gzip_is_skipped_not_fatal(self) -> None:
        # A gzip magic header followed by a corrupt deflate stream raises
        # zlib.error ("invalid code lengths set") -- which is neither OSError nor
        # EOFError. grep_path must skip the file, not let it abort the search.
        payload = bytes([0x1F, 0x8B, 0x08, 0x00, 0, 0, 0, 0, 0, 0xFF]) + bytes([0x05] * 30)
        path = self._write("corrupt.gz", payload)
        self.assertEqual(self.gt.grep_path(path), "")

    def test_missing_file_is_empty(self) -> None:
        self.assertEqual(self.gt.grep_path(os.path.join(self.root, "nope.txt")), "")


class MultiBlockTestCase(TestCase):
    """Force the slow, multi-block read path and confirm it matches a single read."""

    # A body large enough to span several blocks once READ_BLOCKSIZE is shrunk,
    # with matches surrounded by context that must survive block boundaries.
    body = (b"alpha\n" * 4 + b"needle one\n" + b"beta\n" * 6 + b"needle two\n" + b"gamma\n" * 4).decode()

    def _grep(self, options: grin.Options) -> BlockContextType:
        return grin.GrepText(re.compile("needle"), options).do_grep(BytesIO(self.body.encode()))

    def test_multiblock_equals_singleblock_no_context(self) -> None:
        options = grin.Options()
        expected = self._grep(options)
        with mock.patch("grin.main.READ_BLOCKSIZE", 16):
            self.assertEqual(self._grep(options), expected)

    def test_multiblock_equals_singleblock_with_context(self) -> None:
        options = grin.Options(before_context=2, after_context=2)
        expected = self._grep(options)
        with mock.patch("grin.main.READ_BLOCKSIZE", 16):
            self.assertEqual(self._grep(options), expected)

    def test_multiblock_finds_both_matches(self) -> None:
        with mock.patch("grin.main.READ_BLOCKSIZE", 16):
            result = self._grep(grin.Options())
        self.assertEqual([line for _, _, line, _ in result], ["needle one\n", "needle two\n"])


class ReportTestCase(TestCase):
    """Exercise the formatting branches of GrepText.report()."""

    match: BlockContextType = [(0, grin.main.MATCH, "foo\n", [(0, 3)])]

    def _report(
        self,
        options: grin.Options,
        context: BlockContextType | None = None,
        filename: str = "f.txt",
    ) -> str:
        context = self.match if context is None else context
        return grin.GrepText(re.compile("foo"), options).report(context, filename)

    def test_empty_context_is_empty_string(self) -> None:
        self.assertEqual(self._report(grin.Options(), context=[]), "")

    def test_files_with_matches_shows_only_filename(self) -> None:
        self.assertEqual(self._report(grin.Options(show_match=False)), "f.txt\n")

    def test_line_numbers_default(self) -> None:
        self.assertEqual(
            self._report(grin.Options(show_filename=False)),
            "    1 : foo\n",
        )

    def test_no_line_numbers(self) -> None:
        self.assertEqual(
            self._report(grin.Options(show_filename=False, show_line_numbers=False)),
            "foo\n",
        )

    def test_emacs_format(self) -> None:
        self.assertEqual(self._report(grin.Options(show_emacs=True)), "f.txt:1: foo\n")

    def test_filename_header_when_shown(self) -> None:
        out = self._report(grin.Options())
        self.assertTrue(out.startswith("f.txt:\n"))

    def test_color_wraps_match_span(self) -> None:
        out = self._report(grin.Options(use_color=True, show_filename=False, show_line_numbers=False))
        self.assertEqual(out, "\x1b[30;43mfoo\x1b[0m\n")

    def test_color_offset_tracking_two_spans(self) -> None:
        # Two spans on one line: the second span's offset must account for the
        # color codes inserted around the first.
        context: BlockContextType = [(0, grin.main.MATCH, "foo bar foo\n", [(0, 3), (8, 11)])]
        out = self._report(
            grin.Options(use_color=True, show_filename=False, show_line_numbers=False),
            context=context,
        )
        self.assertEqual(out, "\x1b[30;43mfoo\x1b[0m bar \x1b[30;43mfoo\x1b[0m\n")


class UniquifyContextTestCase(TestCase):
    def setUp(self) -> None:
        self.gt = grin.GrepText(re.compile("x"))

    def test_match_preferred_over_context_on_same_line(self) -> None:
        context: BlockContextType = [
            (5, grin.main.POST, "a\n", None),
            (5, grin.main.MATCH, "a\n", [(0, 1)]),
            (3, grin.main.PRE, "b\n", None),
        ]
        self.assertEqual(
            self.gt.uniquify_context(context),
            [(3, grin.main.PRE, "b\n", None), (5, grin.main.MATCH, "a\n", [(0, 1)])],
        )

    def test_post_preferred_when_no_match(self) -> None:
        context: BlockContextType = [
            (2, grin.main.PRE, "p\n", None),
            (2, grin.main.POST, "p\n", None),
        ]
        self.assertEqual(self.gt.uniquify_context(context), [(2, grin.main.POST, "p\n", None)])


class GrepAFileTestCase(TestCase):
    """grep_a_file() uses a caller-supplied opener and special-cases stdin."""

    def test_stdin_dash(self) -> None:
        gt = grin.GrepText(re.compile("needle"))
        with mock.patch("sys.stdin", StringIO("foo\nthe needle here\nbar\n")):
            out = gt.grep_a_file("-")
        self.assertIn("needle here", out)
        self.assertIn("<STDIN>", out)

    def test_missing_file_raises(self) -> None:
        gt = grin.GrepText(re.compile("needle"))
        with self.assertRaises(OSError):
            gt.grep_a_file("/no/such/file/here.txt")
