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


__all__ = ["Color", "Style", "STYLES"]


from dataclasses import dataclass
from enum import IntEnum
from typing import Optional


class Color(IntEnum):
    BLACK = 0
    RED = 1
    GREEN = 2
    YELLOW = 3
    BLUE = 4
    MAGENTA = 5
    CYAN = 6
    WHITE = 7
    DEFAULT = 8


@dataclass
class Style:
    """Wraps a string with ANSI color escape sequences corresponding to the
    style parameters given.

    All of the color and style parameters are optional.

    Parameters
    ----------
    fg : str
        Foreground color of the text.  One of (black, red, green, yellow, blue,
        magenta, cyan, white, default)
    bg : str
        Background color of the text.  Color choices are the same as for fg.
    bold : bool
        Whether or not to display the text in bold.
    underline : bool
        Whether or not to underline the text.
    reverse : bool
        Whether or not to show the text in reverse video.
    """

    bg: Optional[Color] = None
    fg: Optional[Color] = None
    bold: bool = False
    underline: bool = False
    reverse: bool = False

    @property
    def start(self):
        style_fragments = []
        if self.fg is not None:
            # Foreground colors go from 30-39
            style_fragments.append(self.fg + 30)
        if self.bg is not None:
            # Background colors go from 40-49
            style_fragments.append(self.bg + 40)
        if self.bold:
            style_fragments.append(1)
        if self.underline:
            style_fragments.append(4)
        if self.reverse:
            style_fragments.append(7)
        return "\x1b[" + ";".join(map(str, style_fragments)) + "m"

    @property
    def end(self):
        return "\x1b[0m"

    def apply(self, text):
        """Wraps a string with ANSI color escape sequences.

        Parameters
        ----------
        text : str

        Returns
        -------
        A string with embedded color escape sequences.
        """

        return self.start + text + self.end


STYLES = {
    "filename": Style(fg=Color.GREEN, bold=True),
    "searchterm": Style(fg=Color.BLACK, bg=Color.YELLOW),
}
