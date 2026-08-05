# Program Resource Reporter

* Author: Justin

This add-on allows you to monitor RAM and CPU usage of your currently focused program.

## Commands

* NVDA+Shift+9: Announces the current program's CPU usage as a share of the
  whole processor, the same figure Task Manager shows on its "Processes" tab.
* NVDA+Shift+0: Announces physical RAM usage for the current program.

Both commands cover the focused program and all of its child processes, so a
browser or editor that splits its work across many processes is reported as a
single total. They work in NVDA's "on demand" speech mode.

## What the numbers mean, and what they don't

These figures are measurements, not exact truths. The limits are worth knowing:

* **Memory** is unique set size: the memory that would actually be freed if the
  program closed. It deliberately excludes pages shared with other programs
  (Windows DLLs, the .NET or Electron runtime), because counting those once per
  process inflates a multi-process program's total two- to threefold.
* **CPU** is sampled over a fraction of a second, not averaged over time. A
  program doing bursty work will read differently on each press. That is the
  measurement working correctly, not a fault.
* **It can differ from Task Manager by a percent or two.** Modern Windows folds
  processor frequency (turbo and throttling) into the CPU figure it shows; the
  raw process times this add-on reads do not. Both are right by their own
  definition, but on a boosting or throttling machine they will not match to the
  decimal.
* **There is no per-core breakdown.** Windows does not report which core a
  process' CPU time was spent on through any interface available to an add-on;
  obtaining it would need a kernel trace session. Versions before 2.3.0 appeared
  to show per-core figures, but those were invented rather than measured.
* **Protected processes are counted as missing.** If part of a program runs with
  higher privileges than NVDA, it cannot be inspected, and the announcement will
  say so rather than quietly reporting a low total.
* **"The program" means a process and its descendants.** A program whose helper
  processes are not its children will be under-reported, and one that launches an
  unrelated program will include it.

## Requirements

* NVDA 2024.1 or later

## Changes

### Version 2.3.0

* CPU and memory are now sampled on a background thread, so NVDA no longer
  freezes while measuring programs that own many processes.
* CPU is now one figure: the program's share of the whole processor, matching
  Task Manager's "Processes" tab. It also no longer reads 0% when a command is
  repeated within a quarter of a second.
* Per-core reporting is gone, on purpose. Windows exposes no per-process,
  per-core figure to an add-on without a kernel trace session, so the old
  breakdown was invented rather than measured; it filled imaginary cores to 100%
  in turn.
* Dropped the separate "averaged across all cores" command too; with a single
  CPU reading it served no purpose.
* Memory reporting no longer double-counts shared memory. Previous versions
  summed each process' working set, counting shared DLLs and runtimes once per
  process; a typical editor reported around 2 GB when its real footprint was
  under 1 GB.
* Totals that are missing a process NVDA is not allowed to inspect now say so,
  instead of being announced as though they were complete.
* Error messages are translatable again, and all strings carry translator
  comments.

### Version 2.2.0

* NVDA 2025.1 compatibility.
* Add-on now supports "on-demand" speech mode.
* Enhanced error handling and code quality improvements.
* Updated minimum NVDA version to 2024.1.

### Version 2.1.0

* Added new feature to report average CPU usage across all cores.

### Version 2.0.0

* Now monitors CPU usage alongside RAM.
* Commands are now under their own category "Program Resource Usage" in Input Gestures.

### Version 1.0.0

* Initial release with RAM usage reporting.
