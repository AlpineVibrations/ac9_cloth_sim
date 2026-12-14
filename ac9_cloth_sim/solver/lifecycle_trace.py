# SPDX-License-Identifier: GPL-3.0-or-later
"""Append-only lifecycle diagnostics, flushed before returning; independent of normal shutdown.

Off unless the user turns on Record UI Timing (Experimental Features): latency_trace.sync calls set_enabled with a
'lifecycle' folder inside that recording session's folder, so the timing log, the click log and this log are in one
place. LEGACY_PARENT is where earlier versions wrote, always on (only pruned now)."""
import json
import os
import shutil
import tempfile
import time

LEGACY_PARENT = os.path.join(tempfile.gettempdir(), 'ac9_cloth_sim_lifecycle')
KEEP_DAYS = 7
_folder = None                   # the recording session's lifecycle folder while on
_stream = None
_stream_key = None


def set_enabled(flag, folder=None):
    """On (writing into folder) / off for this process (the add-on's Record UI Timing switch)."""
    global _folder, _stream
    _folder = str(folder) if flag and folder else None
    if _folder is None and _stream is not None:
        try:
            _stream.close()
        except OSError:
            pass
        _stream = None


def directory():
    """AC9_LIFECYCLE_DIR overrides the session folder; 0 disables diagnostics. Unset: the recording session's folder
    while recording is on, else '0'."""
    value = os.environ.get('AC9_LIFECYCLE_DIR')
    if value is not None:
        return value
    return _folder or '0'


def prune(parent=LEGACY_PARENT, keep_days=KEEP_DAYS, keep=(), now=None):
    """Delete the session folders under parent last changed more than keep_days ago (never one in keep). Pure file
    operations, safe on a worker thread. Returns how many were deleted."""
    now = time.time() if now is None else now
    keep = {os.path.normcase(os.path.abspath(k)) for k in keep}
    gone = 0
    try:
        entries = list(os.scandir(parent))
    except OSError:
        return 0
    for e in entries:
        try:
            if not e.is_dir(follow_symlinks=False) or os.path.normcase(os.path.abspath(e.path)) in keep:
                continue
            if now - e.stat(follow_symlinks=False).st_mtime < keep_days * 86400.0:
                continue
            shutil.rmtree(e.path, ignore_errors=True)
            gone += not os.path.exists(e.path)
        except OSError:
            continue
    return gone


def mark(event, **fields):
    global _stream, _stream_key
    folder = directory()
    if not folder or folder == '0':
        return
    try:
        row = dict(wall_ns=time.time_ns(), monotonic_ns=time.perf_counter_ns(),
                   pid=os.getpid(), ppid=os.getppid(), event=event, **fields)
        key = (folder, os.getpid())
        if _stream is None or _stream_key != key or _stream.closed:
            if _stream is not None:
                _stream.close()
            os.makedirs(folder, exist_ok=True)
            _stream = open(os.path.join(folder, f'{os.getpid()}.jsonl'), 'a', encoding='utf-8')
            _stream_key = key
        _stream.write(json.dumps(row, ensure_ascii=True) + '\n')
        _stream.flush()
    except (OSError, ValueError, TypeError):
        pass
