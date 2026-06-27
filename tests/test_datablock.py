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
Tests for the DataBlock container used by the block-reading code in grin.main.
"""

from unittest import TestCase

from grin.datablock import DataBlock


class DataBlockTestCase(TestCase):
    def test_defaults(self) -> None:
        block = DataBlock()
        self.assertEqual(block.data, "")
        self.assertEqual(block.start, 0)
        self.assertEqual(block.end, 0)
        self.assertEqual(block.before_count, 0)
        self.assertFalse(block.is_last)

    def test_default_blocks_compare_equal(self) -> None:
        # main.EMPTY_DATABLOCK relies on default instances being equal.
        self.assertEqual(DataBlock(), DataBlock())

    def test_field_assignment(self) -> None:
        block = DataBlock(data="abc\ndef\n", start=4, end=8, before_count=1, is_last=True)
        self.assertEqual(block.data, "abc\ndef\n")
        self.assertEqual(block.start, 4)
        self.assertEqual(block.end, 8)
        self.assertEqual(block.before_count, 1)
        self.assertTrue(block.is_last)

    def test_equality_is_value_based(self) -> None:
        self.assertEqual(DataBlock(data="x", start=1), DataBlock(data="x", start=1))
        self.assertNotEqual(DataBlock(data="x"), DataBlock(data="y"))
