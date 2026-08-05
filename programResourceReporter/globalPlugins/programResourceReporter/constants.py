# Program Resource Reporter addon for NVDA
# Copyright (C) 2024-2026
# This file is covered by the GNU General Public License.
# See the file LICENSE for more details.

# Seconds to wait between the two CPU samples that a percentage is derived from.
# psutil needs two readings of a process' CPU times to compute a usage figure;
# shorter windows are dominated by sampling noise, longer ones make the command
# feel unresponsive.
CPU_SAMPLE_INTERVAL = 0.4

# Upper bound on how many processes of one application are sampled. A browser
# can easily own well over a hundred children, and each one costs a system call
# per sample.
MAX_SAMPLED_PROCESSES = 200
