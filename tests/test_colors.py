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
Tests for the ANSI color/style helpers in grin.colors.
"""

from unittest import TestCase

from grin.colors import Color, Style, STYLES


class StyleStartTestCase(TestCase):
    def test_no_attributes_is_empty_sgr(self) -> None:
        # No fragments -> an (empty) SGR sequence.
        self.assertEqual(Style().start, "\x1b[m")

    def test_foreground_color_codes_30_to_39(self) -> None:
        self.assertEqual(Style(fg=Color.RED).start, "\x1b[31m")
        self.assertEqual(Style(fg=Color.DEFAULT).start, "\x1b[38m")

    def test_background_color_codes_40_to_49(self) -> None:
        self.assertEqual(Style(bg=Color.YELLOW).start, "\x1b[43m")

    def test_bold_underline_reverse_flags(self) -> None:
        self.assertEqual(Style(bold=True).start, "\x1b[1m")
        self.assertEqual(Style(underline=True).start, "\x1b[4m")
        self.assertEqual(Style(reverse=True).start, "\x1b[7m")

    def test_combination_preserves_fragment_order(self) -> None:
        # Order is fg, bg, bold, underline, reverse.
        style = Style(fg=Color.BLACK, bg=Color.YELLOW, bold=True, underline=True, reverse=True)
        self.assertEqual(style.start, "\x1b[30;43;1;4;7m")


class StyleEndAndApplyTestCase(TestCase):
    def test_end_is_reset(self) -> None:
        self.assertEqual(Style(fg=Color.RED).end, "\x1b[0m")

    def test_apply_wraps_text(self) -> None:
        style = Style(fg=Color.GREEN, bold=True)
        self.assertEqual(style.apply("hello"), "\x1b[32;1mhello\x1b[0m")

    def test_apply_empty_text(self) -> None:
        self.assertEqual(Style(fg=Color.RED).apply(""), "\x1b[31m\x1b[0m")


class StylesRegistryTestCase(TestCase):
    def test_known_styles_present(self) -> None:
        self.assertIn("filename", STYLES)
        self.assertIn("searchterm", STYLES)

    def test_filename_style(self) -> None:
        style = STYLES["filename"]
        self.assertEqual(style.fg, Color.GREEN)
        self.assertTrue(style.bold)

    def test_searchterm_style(self) -> None:
        style = STYLES["searchterm"]
        self.assertEqual(style.fg, Color.BLACK)
        self.assertEqual(style.bg, Color.YELLOW)
