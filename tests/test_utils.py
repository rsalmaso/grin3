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
Unit tests for the small helpers in grin.utils.
"""

import argparse
import re
from unittest import mock, TestCase

from grin.datablock import DataBlock
from grin.options import Options
from grin.utils import deprecate_option, get_line_offsets, get_regex, is_binary_string, to_str


class ToStrTestCase(TestCase):
    def test_str_passthrough(self) -> None:
        self.assertEqual(to_str("already a str"), "already a str")

    def test_decode_utf8(self) -> None:
        self.assertEqual(to_str("Rémy".encode("utf8")), "Rémy")

    def test_latin1_fallback_on_invalid_utf8(self) -> None:
        # 0xe9 is a valid latin1 'é' but not valid standalone UTF-8.
        self.assertEqual(to_str(b"R\xe9my"), "R\xe9my")

    def test_explicit_encoding(self) -> None:
        self.assertEqual(to_str("Rémy".encode("latin1"), encoding="latin1"), "Rémy")


class IsBinaryStringTestCase(TestCase):
    def test_empty_is_text(self) -> None:
        self.assertFalse(is_binary_string(b""))

    def test_plain_ascii_is_text(self) -> None:
        self.assertFalse(is_binary_string(b"hello world\n"))

    def test_allowed_control_chars_are_text(self) -> None:
        # bell, backspace, tab, lf, ff, cr, esc are all considered text.
        self.assertFalse(is_binary_string(bytes([7, 8, 9, 10, 12, 13, 27])))

    def test_utf8_high_bytes_are_text(self) -> None:
        self.assertFalse(is_binary_string("Rémy\n".encode("utf8")))

    def test_nul_byte_is_binary(self) -> None:
        self.assertTrue(is_binary_string(b"abc\x00def"))

    def test_other_control_byte_is_binary(self) -> None:
        # 0x00..0x06 (except the allowed set) classify as binary.
        self.assertTrue(is_binary_string(b"abc\x01def"))


class GetLineOffsetsTestCase(TestCase):
    def test_single_line_no_newline(self) -> None:
        block = DataBlock(data="abc", start=0, end=3)
        self.assertEqual(get_line_offsets(block), ([0, 3], 0))

    def test_multiple_lines_with_trailing_newline(self) -> None:
        block = DataBlock(data="abc\ndef\nghi\n", start=0, end=12)
        self.assertEqual(get_line_offsets(block), ([0, 4, 8, 12], 3))

    def test_multiple_lines_without_trailing_newline(self) -> None:
        # A trailing EOF "line start" is appended so successive offsets bound
        # each line, but it does not count as a newline-terminated line.
        block = DataBlock(data="abc\ndef\nghi", start=0, end=11)
        self.assertEqual(get_line_offsets(block), ([0, 4, 8, 11], 2))

    def test_empty_block(self) -> None:
        block = DataBlock(data="", start=0, end=0)
        self.assertEqual(get_line_offsets(block), ([0], 0))

    def test_only_lines_within_window_are_counted(self) -> None:
        # Newlines sit at offsets 2, 5, 8, 11. Only those in [start, end) -> 5, 8.
        block = DataBlock(data="aa\nbb\ncc\ndd\n", start=3, end=9)
        self.assertEqual(get_line_offsets(block), ([0, 3, 6, 9, 12], 2))


class GetRegexTestCase(TestCase):
    def test_plain_compile(self) -> None:
        regex = get_regex(Options(regex="foo"))
        self.assertTrue(regex.search("a foo b"))
        self.assertEqual(regex.pattern, "foo")

    def test_fixed_string_escapes_metachars(self) -> None:
        regex = get_regex(Options(regex="foo(", fixed_string=True))
        self.assertTrue(regex.search("def foo("))
        self.assertFalse(regex.search("fooX"))

    def test_word_regexp_wraps_boundaries(self) -> None:
        regex = get_regex(Options(regex="test", word_regexp=True))
        self.assertTrue(regex.search("a test."))
        self.assertFalse(regex.search("testing"))

    def test_re_flags_are_combined(self) -> None:
        regex = get_regex(Options(regex="foo", re_flags=[re.I, re.M]))
        self.assertTrue(regex.flags & re.I)
        self.assertTrue(regex.flags & re.M)
        self.assertTrue(regex.search("FOO"))

    def test_invalid_pattern_raises(self) -> None:
        with self.assertRaises(re.error):
            get_regex(Options(regex="(unclosed"))


class DeprecateOptionTestCase(TestCase):
    def test_suppressed_without_help_verbose(self) -> None:
        with mock.patch("sys.argv", ["grin", "foo"]):
            self.assertEqual(deprecate_option("some help"), argparse.SUPPRESS)

    def test_shown_with_help_verbose(self) -> None:
        with mock.patch("sys.argv", ["grin", "--help-verbose"]):
            self.assertEqual(deprecate_option("some help"), "some help")
