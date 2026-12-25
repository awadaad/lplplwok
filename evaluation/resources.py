"""Opt-in resource measurements for isolated offline replays."""
import csv
import functools
import json
import platform
import shutil
import subprocess
import threading
import time
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

import psutil


def gpu_snapshot():
    if not shutil.which("nvidia-smi"):
        return [], "nvidia-smi unavailable"
    try:
        data = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total,utilization.gpu",
             "--format=csv,noheader,nounits"], timeout=3, text=True, stderr=subprocess.DEVNULL)
        rows = []
        for index, name, used, total, busy in csv.reader(data.splitlines(), skipinitialspace=True):
            rows.append(dict(index=int(index), name=name, used_mib=int(used), total_mib=int(total),
                             busy_percent=int(busy) if busy.isdigit() else None))
        return rows, None if rows else "No GPU returned"
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return [], type(error).__name__


def tree_bytes(process):
    total = 0
    for p in [process] + process.children(recursive=True):
        try:
            total += p.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return total


@contextmanager
def profile(editor, destination):
    """Measure inclusive stage times and sampled memory. No paths or media in report."""
    process = psutil.Process()
    stop = threading.Event()
    stages, devices = {}, {}
    stats = dict(os=platform.system(), python=platform.python_version(), cpu=platform.machine(), logical_threads=psutil.cpu_count(),
                 system_ram_mib=round(psutil.virtual_memory().total/2**20),
                 peak_tree_rss_mib=0, samples=0, stages=stages, gpu=devices,
                 models="AI, vision and interpolation disabled for controlled replay")
    def sample():
        next_gpu = 0
        while not stop.is_set():
            stats['samples'] += 1
            stats['peak_tree_rss_mib'] = max(stats['peak_tree_rss_mib'], round(tree_bytes(process)/2**20, 1))
            if time.monotonic() >= next_gpu:
                rows, error = gpu_snapshot()
                if error:
                    stats['gpu_warning'] = error
                for row in rows:
                    device = devices.setdefault(row["index"], dict(name=row["name"], total_mib=row["total_mib"],
                                                initial_mib=row["used_mib"], peak_device_mib=0, peak_busy_percent=None))
                    device["peak_device_mib"] = max(device["peak_device_mib"], row["used_mib"])
                    if row["busy_percent"] is not None:
                        device["peak_busy_percent"] = max(device["peak_busy_percent"] or 0, row["busy_percent"])
                next_gpu = time.monotonic() + 1
            stop.wait(.2)

    def timed(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            begin = time.perf_counter()
            try:
                return fn(*args, **kwargs)
            finally:
                item = stages.setdefault(fn.__name__, dict(seconds=0, calls=0))
                item['seconds'] = round(item['seconds'] + time.perf_counter() - begin, 4)
                item['calls'] += 1
        return wrapper

    with ExitStack() as stack:
        for module, names in [(editor, ('analyze', 'prepare_music', 'plan_montage', 'build_audio',
                                        'render', 'qc_render', 'make_preview', 'pick_encoder')),
                              (editor.competition, ('inspect_render',))]:
            for name in names:
                stack.enter_context(patch.object(module, name, timed(getattr(module, name))))
        worker = threading.Thread(target=sample, daemon=True)
        worker.start()
        start = time.perf_counter()
        try:
            yield
        finally:
            stats['wall_s'] = round(time.perf_counter() - start, 3)
            stop.set()
            worker.join()
            stats['encoder'] = editor.selected_encoder()
            if editor._ENC:
                stats['encoder_note'] = 'Explicit evaluation override; hardware capability not established by this selection'
            elif stats['encoder'] == 'libx264':
                stats['encoder_note'] = 'No hardware encoder passed the exact-profile FFmpeg encode/decode probe'
            destination.write_text(json.dumps(stats, indent=2), encoding='utf-8')
