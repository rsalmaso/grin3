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

"""Grep many files concurrently, yielding reports in the original order.

The bottleneck is GIL-bound Python (regex + report building), so on a standard
CPython build threads cannot help -- we use *processes* (separate GILs). On a
free-threaded build (``Py_GIL_DISABLED``) there is no GIL, so threads are used
(no pickling, shared memory). Either way results are yielded in input order.
"""

from collections.abc import Iterable, Iterator
import functools
import os
import sysconfig

from .main import GrepText
from .options import Options
from .utils import get_regex

__all__ = ["parallel_grep", "resolve_jobs"]

# True on free-threaded CPython (PEP 703), where threads run Python in parallel.
GIL_DISABLED = bool(sysconfig.get_config_var("Py_GIL_DISABLED"))

# Below this many files the pool's startup cost outweighs the win.
MIN_PARALLEL_FILES = 16

# Per-process GrepText, built once by the pool initializer (process backend).
_worker_grep: GrepText | None = None
_worker_encoding: str = "utf8"


def _init_worker(options: Options) -> None:
    global _worker_grep, _worker_encoding
    _worker_grep = GrepText(get_regex(options), options)
    _worker_encoding = options.encoding


def _grep_in_worker(filename: str) -> str:
    grep = _worker_grep
    if grep is None:  # the pool initializer always sets it; guard for type-checkers
        raise RuntimeError("worker GrepText is not initialized")
    return grep.grep_path(filename, _worker_encoding)


def resolve_jobs(jobs: int) -> int:
    """Turn a ``--jobs`` value into a worker count: 0 means auto (CPU count)."""
    if jobs > 0:
        return jobs
    return os.cpu_count() or 1


def parallel_grep(grep_text: GrepText, options: Options, filenames: Iterable[str], jobs: int) -> Iterator[str]:
    """Yield each file's grep report, in input order, grepping in parallel.

    ``grep_text`` is used directly for the sequential and thread backends;
    ``options`` is sent to worker processes to rebuild a GrepText there (bound
    methods are not picklable under the spawn/forkserver start methods).
    """
    workers = resolve_jobs(jobs)
    files = list(filenames)
    if workers <= 1 or len(files) < MIN_PARALLEL_FILES:
        for filename in files:
            yield grep_text.grep_path(filename, options.encoding)
        return

    # ~16 chunks per worker balances load while amortizing dispatch overhead.
    chunksize = max(1, len(files) // (workers * 16))
    if GIL_DISABLED:
        from concurrent.futures import ThreadPoolExecutor

        grep_one = functools.partial(grep_text.grep_path, encoding=options.encoding)
        with ThreadPoolExecutor(max_workers=workers) as thread_pool:
            yield from thread_pool.map(grep_one, files, chunksize=chunksize)
    else:
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker, initargs=(options,)) as process_pool:
            yield from process_pool.map(_grep_in_worker, files, chunksize=chunksize)
