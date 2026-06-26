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

from dataclasses import dataclass, field
import re

__all__ = ["Options"]


@dataclass
class Options:
    before_context: int = 0
    after_context: int = 0
    show_line_numbers: bool = True
    show_match: bool = True
    show_filename: bool = True
    show_emacs: bool = False
    skip_hidden_dirs: bool = False
    skip_hidden_files: bool = False
    skip_backup_files: bool = True
    skip_dirs: set[str] | str = field(default_factory=set)
    skip_exts: set[str] | str = field(default_factory=set)
    skip_symlink_dirs: bool = True
    skip_symlink_files: bool = True
    binary_bytes: int = 4096
    re_flags: list[re.RegexFlag] = field(default_factory=list)
    fixed_string: bool = False
    word_regexp: bool = False
    use_color: bool = False
    encoding: str = "utf8"
    regex: str = ""
    files: list[str] = field(default_factory=list)
    sys_path: bool = False
    files_from_file: str | None = None
    null_separated: bool = False
    include: str = "*"
    respect_ignore_files: bool = True
    jobs: int = 0
