# Program Resource Reporter addon for NVDA
# Copyright (C) 2024-2026
# This file is covered by the GNU General Public License.
# See the file LICENSE for more details.

"""Reports CPU and RAM usage of the currently focused application."""

import threading
from enum import Enum

import addonHandler
import globalPluginHandler
import queueHandler
import ui
from logHandler import log
from scriptHandler import script

from .utils import (
	collect_process_tree,
	format_size,
	get_focused_process_info,
	total_cpu_usage,
	total_memory_usage,
)

addonHandler.initTranslation()


class MetricType(Enum):
	"""The kinds of resource usage this add-on can report."""

	RAM = "ram"
	CPU = "cpu"


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	"""Announces resource usage for the focused application on request."""

	# Translators: The name of the Input Gestures category for this add-on.
	scriptCategory = _("Program Resource Usage")

	def __init__(self):
		super().__init__()
		self._reportInProgress = threading.Event()
		self._terminating = threading.Event()

	def terminate(self):
		self._terminating.set()
		super().terminate()

	def _startReport(self, metricType: MetricType) -> None:
		"""Gather and announce a metric without blocking NVDA's main thread.

		Reading the focus object must happen here, on the main thread; the
		psutil calls are handed to a worker because they block for as long as
		the CPU sampling window.
		"""
		if self._reportInProgress.is_set():
			# A previous request is still sampling. Dropping this one keeps
			# repeated presses from queueing up several announcements.
			return
		try:
			programName, pid = get_focused_process_info()
		except Exception:
			log.error("Could not identify the focused application", exc_info=True)
			programName, pid = None, None
		if not programName or pid is None:
			# Translators: Announced when the focused application cannot be identified.
			ui.message(_("Cannot access program information"))
			return
		self._reportInProgress.set()
		threading.Thread(
			target=self._reportInBackground,
			args=(metricType, programName, pid),
			name="programResourceReporter",
			daemon=True,
		).start()

	def _reportInBackground(self, metricType: MetricType, programName: str, pid: int) -> None:
		try:
			message = self._buildMessage(metricType, programName, pid)
		except Exception:
			log.error(f"Could not report {metricType.value} usage", exc_info=True)
			# Translators: Announced when resource usage could not be determined.
			message = _("Cannot get process information")
		finally:
			self._reportInProgress.clear()
		if self._terminating.is_set():
			return
		queueHandler.queueFunction(queueHandler.eventQueue, ui.message, message)

	def _buildMessage(self, metricType: MetricType, programName: str, pid: int) -> str:
		"""Sample the process tree and render the announcement.

		Blocks; runs on the worker thread only.
		"""
		processes, skipped = collect_process_tree(pid)
		if not processes:
			# Translators: Announced when the application exited before it could be measured.
			return _("Program is no longer running")
		if metricType is MetricType.RAM:
			usage = total_memory_usage(processes)
			build = self._buildMemoryMessage
		else:
			usage = total_cpu_usage(processes)
			build = self._buildCpuMessage
		if usage is None:
			# Translators: Announced when NVDA is not permitted to inspect the program.
			return _("Cannot access process (requires administrator privileges)")
		return self._noteIncomplete(build(programName, usage.value), usage.unavailable + skipped)

	def _buildMemoryMessage(self, programName: str, usedBytes: float) -> str:
		# Translators: Reports how much memory a program is using.
		# {} is replaced with the program name and then the amount of memory.
		return _("{} is using {} of physical ram").format(programName, format_size(int(usedBytes)))

	def _buildCpuMessage(self, programName: str, percent: float) -> str:
		# percent is already a share of the whole processor (0-100), the figure
		# Task Manager shows on its Processes tab.
		# Translators: Reports a program's total CPU usage. {} is replaced with the
		# program name, then the percentage.
		return _("{}, Average CPU Usage: {:.1f}%").format(programName, percent)

	def _noteIncomplete(self, report: str, unavailable: int) -> str:
		"""Flag a total that is missing processes, so it is not heard as exact."""
		if not unavailable:
			return report
		return ngettext(
			# Translators: Warns that a usage total is incomplete because a
			# process could not be inspected. {report} is the usage announcement,
			# {count} the number of processes left out.
			"{report}; total may be higher, {count} process could not be read",
			"{report}; total may be higher, {count} processes could not be read",
			unavailable,
		).format(report=report, count=unavailable)

	@script(
		# Translators: Input help message for the report RAM usage command.
		description=_("Reports physical RAM usage of the current program"),
		gesture="kb:NVDA+shift+0",
		speakOnDemand=True,
	)
	def script_announceProgramRAMUsage(self, gesture):
		self._startReport(MetricType.RAM)

	@script(
		# Translators: Input help message for the report CPU usage command.
		description=_("Reports total CPU usage of the current program"),
		gesture="kb:NVDA+shift+9",
		speakOnDemand=True,
	)
	def script_announceProgramCPUUsage(self, gesture):
		self._startReport(MetricType.CPU)
