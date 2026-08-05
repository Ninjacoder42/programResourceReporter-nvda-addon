# Program Resource Reporter addon for NVDA
# Copyright (C) 2024-2026
# This file is covered by the GNU General Public License.
# See the file LICENSE for more details.

"""Process sampling and formatting helpers.

Everything in this module that touches psutil may block, and must therefore be
called from a background thread rather than from NVDA's main thread. The only
exception is `get_focused_process_info`, which reads NVDA's focus object and so
must be called from the main thread.
"""

import time
from typing import List, NamedTuple, Optional, Tuple

import psutil

import addonHandler
import api

from .constants import CPU_SAMPLE_INTERVAL, MAX_SAMPLED_PROCESSES

addonHandler.initTranslation()

KILOBYTE = 1024
MEGABYTE = KILOBYTE ** 2
GIGABYTE = KILOBYTE ** 3


def format_size(bytesValue: int) -> str:
	"""Format a byte count as a short, speakable size."""
	if bytesValue >= GIGABYTE:
		# Translators: A memory size in gigabytes, e.g. "1.5 GB".
		return _("{value:.1f} GB").format(value=bytesValue / GIGABYTE)
	if bytesValue >= MEGABYTE:
		# Translators: A memory size in megabytes, e.g. "512.0 MB".
		return _("{value:.1f} MB").format(value=bytesValue / MEGABYTE)
	if bytesValue >= KILOBYTE:
		# Translators: A memory size in kilobytes, e.g. "64.0 KB".
		return _("{value:.1f} KB").format(value=bytesValue / KILOBYTE)
	# Translators: A memory size in bytes, e.g. "512 bytes".
	return _("{value} bytes").format(value=bytesValue)


def get_focused_process_info() -> Tuple[Optional[str], Optional[int]]:
	"""Return the name and process ID of the application that has focus.

	Must be called from NVDA's main thread, since it reads the focus object.

	Returns:
		A (name, pid) tuple, or (None, None) if the focused application cannot
		be identified.
	"""
	focus = api.getFocusObject()
	appModule = getattr(focus, "appModule", None)
	if not appModule:
		return None, None
	pid = appModule.processID
	try:
		return psutil.Process(pid).name(), pid
	except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
		# appModule.appName is derived from the executable name and remains
		# usable even when the process itself cannot be opened.
		return appModule.appName or None, pid


class Usage(NamedTuple):
	"""A resource measurement, together with how complete it is.

	Attributes:
		value: The measured total.
		unavailable: Number of processes that were refused or truncated, and so
			are missing from `value`. When non-zero the total is a lower bound,
			and callers are expected to say so rather than present it as exact.
	"""

	value: float
	unavailable: int


def collect_process_tree(pid: int) -> Tuple[List[psutil.Process], int]:
	"""Return the process with the given ID plus all of its descendants.

	Blocks; call from a background thread.

	Returns:
		A (processes, skipped) tuple, where `skipped` counts descendants dropped
		by `MAX_SAMPLED_PROCESSES`.
	"""
	try:
		root = psutil.Process(pid)
		processes = [root] + root.children(recursive=True)
	except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
		return [], 0
	skipped = max(0, len(processes) - MAX_SAMPLED_PROCESSES)
	return processes[:MAX_SAMPLED_PROCESSES], skipped


def total_memory_usage(processes: List[psutil.Process]) -> Optional[Usage]:
	"""Sum the unique physical memory held by the given processes.

	Uses unique set size rather than resident set size. RSS on Windows is the
	working set, which counts shared pages (DLLs, the language runtime, shared
	framework code) once per process, so summing it across a process tree
	overstates a program's real footprint by two to three times. USS counts only
	memory that would actually be freed if the program exited, which is the
	figure Task Manager's Memory column approximates.

	Reading USS needs more rights than RSS, but a focused application runs as the
	same user as NVDA, where it is readable in practice.

	Blocks; call from a background thread.

	Returns:
		A `Usage` in bytes, or None if no process could be read at all.
	"""
	total = 0
	unavailable = 0
	readAny = False
	for process in processes:
		try:
			total += process.memory_full_info().uss
			readAny = True
		except psutil.NoSuchProcess:
			# The process exited while we were walking the tree. It genuinely
			# holds no memory now, so this is a complete answer, not a gap.
			continue
		except (psutil.AccessDenied, OSError):
			unavailable += 1
	return Usage(total, unavailable) if readAny else None


def total_cpu_usage(processes: List[psutil.Process]) -> Optional[Usage]:
	"""Measure the process tree's CPU load as a share of the whole machine.

	Blocks for `CPU_SAMPLE_INTERVAL`; call from a background thread. Returns a
	percentage of the entire processor (0 to 100, the figure Task Manager shows on
	its Processes tab), or None if no process could be read.
	"""
	# CPU time is a running counter, so load is the CPU time the tree burned between
	# two reads, over the wall time, over the core count. One perf_counter span covers
	# the whole tree, so every process is measured against the same window; steadier
	# and more accurate than psutil's per-process cpu_percent bookkeeping.
	before = {}
	unavailable = 0
	start = time.perf_counter()
	for process in processes:
		try:
			cpuTimes = process.cpu_times()
			before[process] = cpuTimes.user + cpuTimes.system
		except psutil.NoSuchProcess:
			# Exited while walking the tree; it is burning no CPU now, not a gap.
			continue
		except (psutil.AccessDenied, OSError):
			unavailable += 1
	if not before:
		return None
	time.sleep(CPU_SAMPLE_INTERVAL)
	busy = 0.0
	for process, cpuBefore in before.items():
		try:
			cpuTimes = process.cpu_times()
			busy += (cpuTimes.user + cpuTimes.system) - cpuBefore
		except psutil.NoSuchProcess:
			continue
		except (psutil.AccessDenied, OSError):
			unavailable += 1
	elapsed = time.perf_counter() - start
	if elapsed <= 0:
		return None
	# busy is CPU-seconds summed across every core; scale to one whole processor.
	percent = 100.0 * busy / (elapsed * logical_processor_count())
	# Timing skew can push a pinned program a hair over 100; it cannot use more than
	# the whole machine, so clamp.
	return Usage(max(0.0, min(percent, 100.0)), unavailable)


def logical_processor_count() -> int:
	"""Return the number of logical processors, never less than one."""
	return psutil.cpu_count(logical=True) or 1
