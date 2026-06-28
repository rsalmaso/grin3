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

import bisect
from dataclasses import dataclass, field
import gzip
from io import UnsupportedOperation
import itertools
import os
import re
import stat
import sys
from typing import cast
import zlib

from . import types
from .colors import STYLES
from .datablock import DataBlock
from .options import Options
from .recognizer import GZIP_MAGIC
from .utils import get_line_offsets, is_binary_string, to_str

__all__ = ["GrepText"]

# Maintain the numerical order of these constants. We use them for sorting.
PRE = -1
MATCH = 0
POST = 1

# Target amount of data to read into memory at a time.
READ_BLOCKSIZE = 16 * 1024 * 1024

# Initialize an empty datablock
EMPTY_DATABLOCK = DataBlock()

# Type aliases
BlockContextType = list[tuple[int, int, str, list[tuple[int, int]] | None]]
LineOffsetsType = list[int] | None
LineCountType = int | None


@dataclass
class BuildMatchContext:
    block: DataBlock
    before: int
    after: int
    regex: re.Pattern[str]
    line_num_offset: int
    block_context: BlockContextType = field(default_factory=list)
    line_offsets: LineOffsetsType = None
    line_count: LineCountType = None

    def _call(self, match: re.Match[str]) -> BlockContextType:
        offsets = cast(list[int], self.line_offsets)
        # match offsets are absolute into block.data (finditer is called with
        # pos/endpos, not on a slice).
        abs_start = match.start()
        match_line_num: int = bisect.bisect(offsets, abs_start) - 1
        before_count: int = min(self.before, match_line_num)
        after_count: int = min(self.after, (len(offsets) - 1) - match_line_num - 1)
        line_start = offsets[match_line_num]
        match_line: str = self.block.data[line_start : offsets[match_line_num + 1]]
        # The span of this match within its line.  We already have the match
        # object, so derive the span directly instead of re-scanning the line
        # with the regex.  A line may contain several matches; each produces its
        # own MATCH entry here and uniquify_context() merges their spans.
        spans: list[tuple[int, int]] | None = [(abs_start - line_start, match.end() - line_start)]

        before_ctx: BlockContextType = [
            (
                i + self.line_num_offset,
                PRE,
                self.block.data[offsets[i] : offsets[i + 1]],
                None,
            )
            for i in range(match_line_num - before_count, match_line_num)
        ]
        after_ctx: BlockContextType = [
            (
                i + self.line_num_offset,
                POST,
                self.block.data[offsets[i] : offsets[i + 1]],
                None,
            )
            for i in range(match_line_num + 1, match_line_num + after_count + 1)
        ]
        match_ctx: BlockContextType = [(match_line_num + self.line_num_offset, MATCH, match_line, spans)]
        return before_ctx + match_ctx + after_ctx

    def __call__(self, match: re.Match[str]) -> None:
        # Computing line offsets is expensive, so we do it lazily.  We don't
        # take the extra CPU hit unless there's a regex match in the file.
        if self.line_offsets is None:
            (self.line_offsets, self.line_count) = get_line_offsets(self.block)
        self.block_context += self._call(match)


class GrepText:
    """Grep a single file for a regex by iterating over the lines in a file.

    Attributes
    ----------
    regex : compiled regex
    options : Options or similar
    """

    def __init__(self, regex: re.Pattern[str], options: Options | None = None) -> None:
        # The compiled regex.
        self.regex = regex
        # An equivalent regex with multiline enabled.
        self.regex_m = re.compile(regex.pattern, regex.flags | re.MULTILINE)
        # The options object from parsing the configuration and command line.
        self.options = Options() if options is None else options

    def read_block_with_context(
        self,
        prev: DataBlock | None,
        fp: types.ReadableFile,
        fp_size: int | None,
        encoding: str,
    ) -> DataBlock:
        """Read a block of data from the file, along with some surrounding
        context.

        Parameters
        ----------
        prev : DataBlock, or None
            The result of the previous application of read_block_with_context(),
            or None if this is the first block.

        fp : filelike object
            The source of block data.

        fp_size : int or None
            Size of the file in bytes, or None if the size could not be
            determined.

        Returns
        -------
        A DataBlock representing the "current" block along with context.
        """
        if fp_size is None:
            target_io_size = READ_BLOCKSIZE
            block_main = fp.read(target_io_size)
            is_last_block = len(block_main) < target_io_size
        else:
            remaining = max(fp_size - fp.tell(), 0)
            target_io_size = min(READ_BLOCKSIZE, remaining)
            block_main = fp.read(target_io_size)
            is_last_block = target_io_size == remaining

        if not isinstance(block_main, str):
            block_main = to_str(block_main, encoding)

        if prev is None:
            if is_last_block:
                # FAST PATH: the entire file fits into a single block, so we
                # can avoid the overhead of locating lines of 'before' and
                # 'after' context.
                result = DataBlock(
                    data=block_main,
                    start=0,
                    end=len(block_main),
                    before_count=0,
                    is_last=True,
                )
                return result
            else:
                prev = EMPTY_DATABLOCK

        # SLOW PATH: handle the general case of a large file which is split
        # across multiple blocks.

        # Look back into 'preceding' for some lines of 'before' context.
        if prev.end == 0:
            before_start = 0
            before_count = 0
        else:
            before_start = prev.end - 1
            before_count = 0
            for _ in range(self.options.before_context):
                ofs = prev.data.rfind("\n", 0, before_start)
                before_start = ofs
                before_count += 1
                if ofs < 0:
                    break
            before_start += 1
        before_lines = prev.data[before_start : prev.end]
        # Using readline() to force this block out to a newline boundary...
        try:
            curr_block = prev.data[prev.end :] + block_main + ("" if is_last_block else to_str(fp.readline(), encoding))
        except TypeError as ex:
            print(ex)
            print(prev)
            print(block_main)
            raise ex
        # Read in some lines of 'after' context.
        if is_last_block:
            after_lines = ""
        else:
            after_lines_list = [to_str(fp.readline(), encoding) for i in range(self.options.after_context)]
            after_lines = "".join(after_lines_list)

        result = DataBlock(
            data=to_str(before_lines + curr_block + after_lines, encoding),
            start=len(before_lines),
            end=len(before_lines) + len(curr_block),
            before_count=before_count,
            is_last=is_last_block,
        )
        return result

    def do_grep(self, fp: types.ReadableFile, encoding: str = "utf8") -> BlockContextType:
        """Do a full grep.

        Parameters
        ----------
        fp : filelike object
            An open filelike object.

        Returns
        -------
        A list of 4-tuples (lineno, type (POST/PRE/MATCH), line, spans).  For
        each tuple of type MATCH, **spans** is a list of (start,end) positions
        of substrings that matched the pattern.
        """
        context = []
        line_count = 0
        if isinstance(fp, gzip.GzipFile):
            fp_size = None  # gzipped data is usually longer than the file
        else:
            try:
                file_no = fp.fileno()
            except (AttributeError, UnsupportedOperation):  # doesn't support fileno()
                fp_size = None
            else:
                status = os.fstat(file_no)
                if stat.S_ISREG(status.st_mode):
                    fp_size = status.st_size
                else:
                    fp_size = None

        opts = self.options
        show_match = opts.show_match
        # Line numbers/context need a line count carried across blocks (and the
        # full per-match line bookkeeping); without them we can skip all of it.
        need_line_info = bool(opts.show_line_numbers or opts.show_emacs or opts.before_context or opts.after_context)
        block = self.read_block_with_context(None, fp, fp_size, encoding)
        while block.end > block.start:
            (block_line_count, block_context) = self.do_grep_block(block, line_count - block.before_count)
            context += block_context
            if not show_match:
                # Files-with-matches mode: a single match anywhere is enough, and
                # line numbering is irrelevant, so stop on the first hit and skip
                # the per-block line-count bookkeeping below.
                if context or block.is_last:
                    break
                block = self.read_block_with_context(block, fp, fp_size, encoding)
                continue
            if block.is_last:
                break

            next_block = self.read_block_with_context(block, fp, fp_size, encoding)
            if need_line_info and next_block.end > next_block.start:
                if block_line_count is None:
                    # If the file contains N blocks, then in the best case we
                    # will need to compute line offsets for the first N-1 blocks.
                    # Most files will fit within a single block, so if there are
                    # no regex matches then we can typically avoid computing *any*
                    # line offsets.
                    (_, block_line_count) = get_line_offsets(block)
                line_count += block_line_count
            block = next_block

        # uniquify_context (sort + cross-line dedup) is only needed for the
        # context path, which emits overlapping PRE/POST lines.  -l and the
        # no-context path already return at most one entry per line, in order.
        needs_uniquify = show_match and bool(opts.before_context or opts.after_context)
        if not needs_uniquify:
            return context
        return self.uniquify_context(context)

    def do_grep_block(self, block: DataBlock, line_num_offset: int) -> tuple[int | None, BlockContextType]:
        """Grep a single block of file content.

        Parameters
        ----------
        block : DataBlock
            A chunk of file data.

        line_num_offset: int
            The number of lines preceding block.data.

        Returns
        -------
        tuple of the form
            (line_count, list of (lineno, type (POST/PRE/MATCH), line, spans).
        'line_count' is either the number of lines in the block, or None if
        the line_count was not computed.  For each 4-tuple of type MATCH,
        **spans** is a list of (start,end) positions of substrings that matched
        the pattern.
        """
        # Files-with-matches mode (-l) only needs to know whether the block
        # contains a match, not where.  Stop at the first one and skip the line
        # offsets and per-match context entirely; the returned marker just tells
        # report() there is something to report.
        if not self.options.show_match:
            if self.regex_m.search(block.data, block.start, block.end) is not None:
                return (None, [(0, MATCH, "", None)])
            return (None, [])

        opts = self.options
        if not (opts.before_context or opts.after_context):
            # No-context path: surrounding lines are never needed, so skip
            # building the whole block's line-offset table.  Each matched line is
            # extracted locally (find the newlines around the match), and several
            # matches on one line collapse to a single entry (merging spans);
            # lines never span blocks, so deduping within the block suffices.
            #
            # When line numbers are shown, the line number is tracked with a
            # newline cursor advanced from match to match (matches arrive in
            # ascending order) instead of bisecting a full offsets array.  When
            # they are not, a placeholder 0 is used.
            data = block.data
            numbered = opts.show_line_numbers or opts.show_emacs
            results: BlockContextType = []
            seen: dict[int, int] = {}
            cursor_pos = 0
            cursor_line = 0
            for match in self.regex_m.finditer(data, block.start, block.end):
                ms = match.start()
                line_start = data.rfind("\n", 0, ms) + 1
                new_span = (ms - line_start, match.end() - line_start)
                idx = seen.get(line_start)
                if idx is not None:
                    # Another match on a line already recorded: merge the span so
                    # every occurrence can be colored (matches the full path,
                    # which always populates spans regardless of --color).
                    old = results[idx]
                    results[idx] = (old[0], old[1], old[2], [*(old[3] or []), new_span])
                    continue
                if numbered:
                    cursor_line += data.count("\n", cursor_pos, ms)
                    cursor_pos = ms
                    lineno = cursor_line + line_num_offset
                else:
                    lineno = 0
                nl = data.find("\n", match.end())
                line_end = len(data) if nl < 0 else nl + 1
                seen[line_start] = len(results)
                results.append((lineno, MATCH, data[line_start:line_end], [new_span]))
            # The next block needs this block's line count to offset its numbers.
            block_line_count = data.count("\n", block.start, block.end) if numbered else None
            return (block_line_count, results)

        build_match_context = BuildMatchContext(
            block=block,
            before=self.options.before_context,
            after=self.options.after_context,
            line_num_offset=line_num_offset,
            regex=self.regex,
        )

        # Using re.MULTILINE here, so ^ and $ will work as expected.  Pass
        # pos/endpos instead of slicing block.data to avoid copying the (up to
        # 16 MB) current region; match offsets are then absolute into block.data.
        for match in self.regex_m.finditer(block.data, block.start, block.end):
            build_match_context(match)

        return (build_match_context.line_count, build_match_context.block_context)

    def uniquify_context(self, context: BlockContextType) -> BlockContextType:
        """Remove duplicate lines from the list of context lines.

        A line may produce several MATCH entries (one per match on it); their
        spans are merged into a single MATCH entry so every occurrence can be
        colored.
        """
        context.sort()
        unique_context = []
        for _lineno, group in itertools.groupby(context, lambda ikl: ikl[0]):
            entries = list(group)  # groupby never yields an empty group
            match_entry = None
            merged_spans: list[tuple[int, int]] = []
            for entry in entries:
                if entry[1] == MATCH:
                    # Always prefer a match over PRE/POST context on the same line.
                    if match_entry is None:
                        match_entry = entry
                    if entry[3]:
                        merged_spans.extend(entry[3])
            if match_entry is not None:
                i, kind, line, _spans = match_entry
                unique_context.append((i, kind, line, merged_spans if merged_spans else None))
            else:
                # No match, only PRE and/or POST lines. Use the last one, which
                # should be a POST since we've sorted it that way.
                unique_context.append(entries[-1])

        return unique_context

    def report(self, context_lines: BlockContextType, filename: str | None = None) -> str:
        """Return a string showing the results.

        Parameters
        ----------
        context_lines : list of tuples of (int, PRE/MATCH/POST, str, spans)
            The lines of matches and context.
        filename : str, optional
            The name of the file being grepped, if one exists. If not provided,
            the filename may not be printed out.

        Returns
        -------
        text : str
            This will end in a newline character if there is any text. Otherwise, it
            might be an empty string without a newline.
        """
        if len(context_lines) == 0:
            return ""
        lines = []
        if not self.options.show_match:
            # Just show the filename if we match.
            line = "%s\n" % filename
            lines.append(line)
        else:
            if self.options.show_filename and filename is not None and not self.options.show_emacs:
                line = "%s:\n" % filename
                if self.options.use_color:
                    line = STYLES["filename"].apply(line)
                lines.append(line)
            if self.options.show_emacs:
                template = "%(filename)s:%(lineno)s: %(line)s"
            elif self.options.show_line_numbers:
                template = "%(lineno)5s %(sep)s %(line)s"
            else:
                template = "%(line)s"
            for i, kind, line, spans in context_lines:
                if self.options.use_color and kind == MATCH and spans is not None and "searchterm" in STYLES:
                    style = STYLES["searchterm"]
                    # Build the colorized line in a single left-to-right pass:
                    # interleave the unmatched chunks with the colored matches and
                    # join once, instead of rebuilding the whole line per span.
                    parts = []
                    prev = 0
                    for start, end in spans:
                        parts.append(line[prev:start])
                        parts.append(style.apply(line[start:end]))
                        prev = end
                    parts.append(line[prev:])
                    line = "".join(parts)

                ns = dict(
                    lineno=i + 1,
                    sep={PRE: "-", POST: "+", MATCH: ":"}[kind],
                    line=line,
                    filename=filename,
                )
                line = template % ns
                lines.append(line)
                if not line.endswith("\n"):
                    lines.append("\n")

        text = "".join(lines)
        return text

    def grep_a_file(self, filename: str, opener: types.Opener = open, encoding: str = "utf8") -> str:
        """Grep a single file that actually exists on the file system.

        Parameters
        ----------
        filename : str
            The file to open.
        opener : callable
            A function to call which creates a file-like object. It should
            accept a filename and a mode argument like the builtin open()
            function which is the default.

        Returns
        -------
        report : str
            The grep results as text.
        """
        # Special-case stdin as "-".
        f, filename = (sys.stdin, "<STDIN>") if filename == "-" else (opener(filename, "rb"), filename)
        try:
            unique_context = self.do_grep(f, encoding)
        finally:
            if f is not sys.stdin:
                f.close()
        return self.report(unique_context, filename)

    def grep_path(self, filename: str, encoding: str = "utf8") -> str:
        """Classify and grep a real file in a single open.

        Unlike :meth:`grep_a_file` (which delegates opening to a caller-supplied
        ``opener``), this opens the file once, decides from the first block
        whether it is binary (skipped, empty report) or gzip (decompressed), and
        greps it -- avoiding the second open that content-classification used to
        cost. Used by the grin CLI; ``-`` reads stdin as text.
        """
        if filename == "-":
            return self.report(self.do_grep(sys.stdin, encoding), "<STDIN>")
        try:
            with open(filename, "rb") as fp:
                head = fp.read(self.options.binary_bytes)
                if head[:2] == GZIP_MAGIC:
                    try:
                        with gzip.open(filename) as gz:
                            if is_binary_string(gz.read(self.options.binary_bytes)):
                                return ""
                            gz.seek(0)
                            context = self.do_grep(gz, encoding)
                    # BadGzipFile is an OSError, but a corrupt deflate stream
                    # raises zlib.error (not an OSError) -- treat both, plus a
                    # truncated file (EOFError), as "not searchable" rather than
                    # letting one bad file abort the whole search.
                    except (OSError, EOFError, zlib.error):
                        return ""
                elif is_binary_string(head):
                    return ""
                else:
                    fp.seek(0)
                    context = self.do_grep(fp, encoding)
        except OSError:
            return ""
        return self.report(context, filename)
