"""The capability runner's telemetry sampler: the server's high-water mark and the swap deltas.

This module observes a running ``llama-server`` and records exactly what the artifacts need: the
process's ``VmHWM`` high-water mark in GiB, the ``pswpin``/``pswpout`` swap deltas in GiB, the
minimum ``MemAvailable`` observed in GiB, and -- separately -- the CPU temperature.

**It reimplements no parser.** Every ``/proc`` reader comes from :mod:`run_clean_baseline` by
*object identity* -- :func:`parse_meminfo`, :func:`parse_vmstat`, :func:`parse_vmhwm`,
:func:`page_size`, :func:`read_text` -- so two copies of one parser cannot drift (design §4's
anti-goal). The temperature reader is ``v12.runtime_metrics.read_cpu_temperature_c``, the tree's
only hwmon/thermal discovery path. The functions defined here are *only* thin wrappers that inject
a ``proc_root`` for tests; none of them parses.

**Three absence rules bind the recorded values** (§9.5, §9.7, R48):

* :attr:`PidTelemetry.peak_rss_gib` is the **maximum** ``VmHWM`` observed -- never the last
  ``VmRSS`` sample -- and is ``None``, never ``0.0``, when no reading ever succeeded.
* :attr:`PidTelemetry.available_ram_gib` is the **minimum** observed: a floor. The *pre-run*
  reading the runner takes through :func:`available_gib` is a different quantity (§9.5).
* :func:`swap_delta_gib` returns ``None`` -- never ``0.0`` and never negative -- when the counter is
  absent from either snapshot or when it went backwards; a counter reset is not a measurement.

A missing measurement is never coerced to zero: §11's fit criterion divides by the peak RSS, so a
fabricated ``0.0`` would silently read as "no pressure". Nothing here opens a socket, and nothing
reads a path outside the ``proc_root`` it is handed.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import run_clean_baseline
import v12.runtime_metrics as runtime_metrics
from run_clean_baseline import (
    MIB,
    page_size,
    parse_meminfo,
    parse_vmhwm,
    parse_vmstat,
    read_text,
)

#: The sampling cadence, the same 0.25 s ``run_clean_baseline`` uses.
SAMPLE_INTERVAL_SECONDS = 0.25
GIBI = 1024 ** 3
PROC_ROOT = Path("/proc")

__all__ = [
    "GIBI",
    "MIB",
    "PROC_ROOT",
    "SAMPLE_INTERVAL_SECONDS",
    "PidSampler",
    "PidTelemetry",
    "available_gib",
    "cpu_temperature_c",
    "page_size",
    "parse_meminfo",
    "parse_vmhwm",
    "parse_vmstat",
    "read_meminfo",
    "read_vmstat",
    "swap_delta_gib",
    "vmhwm_bytes",
]


@dataclass(frozen=True)
class PidTelemetry:
    """One sampling session's summary for a single process.

    ``peak_rss_gib`` is the maximum ``VmHWM`` observed, ``available_ram_gib`` the minimum
    ``MemAvailable`` observed, and each swap field is the GiB delta of its counter over the
    session. Every field is ``None`` when its measurement never succeeded; none is ever a
    fabricated ``0.0``.
    """

    peak_rss_gib: float | None
    swap_in_gib: float | None
    swap_out_gib: float | None
    available_ram_gib: float | None
    sample_count: int


def read_meminfo(proc_root: Path = PROC_ROOT) -> dict[str, int]:
    """Return ``proc_root``'s ``meminfo`` parsed by the frozen module's own parser."""
    return parse_meminfo(read_text(str(Path(proc_root) / "meminfo")))


def read_vmstat(proc_root: Path = PROC_ROOT) -> dict[str, int]:
    """Return ``proc_root``'s ``vmstat`` parsed by the frozen module's own parser."""
    return parse_vmstat(read_text(str(Path(proc_root) / "vmstat")))


def available_gib(proc_root: Path = PROC_ROOT) -> float | None:
    """Return ``proc_root``'s ``MemAvailable`` in GiB, or ``None`` when it cannot be read.

    A thin wrapper with no parsing of its own: it reads the file, hands the text to
    ``run_clean_baseline.parse_meminfo`` and the result to ``run_clean_baseline.available_gib``.
    ``None`` -- never ``0.0`` -- when the file is unreadable or the kernel reported no
    ``MemAvailable``.
    """
    try:
        text = read_text(str(Path(proc_root) / "meminfo"))
    except OSError:
        return None
    return run_clean_baseline.available_gib(parse_meminfo(text))


def vmhwm_bytes(pid: int, proc_root: Path = PROC_ROOT) -> int | None:
    """Return ``proc_root``'s ``<pid>/status`` ``VmHWM`` in bytes, or ``None`` when absent.

    ``VmHWM`` is the kernel's own peak-resident-set high-water mark, so this is the process's peak
    RSS rather than a sample that could miss the peak (§9.7). A process that has exited has no
    status file, and that absence is ``None``.
    """
    try:
        text = read_text(str(Path(proc_root) / str(pid) / "status"))
    except OSError:
        return None
    return parse_vmhwm(text)


def swap_delta_gib(
    before: dict[str, int], after: dict[str, int], counter: str, page_bytes: int
) -> float | None:
    """Return ``counter``'s delta in GiB, or ``None`` when it is absent or went backwards.

    ``None`` -- never ``0.0`` -- when ``counter`` is missing from either snapshot or when
    ``after < before``: a counter that went backwards is a reset, not a negative measurement and not
    a zero one. A counter that did not move is a genuine ``0.0``.
    """
    if counter not in before or counter not in after:
        return None
    delta = after[counter] - before[counter]
    if delta < 0:
        return None
    return delta * page_bytes / GIBI


def cpu_temperature_c() -> tuple[float | None, str | None]:
    """Delegate to ``v12.runtime_metrics.read_cpu_temperature_c``.

    A ``(None, None)`` return is an absent disclosure (§9.8), never ``0.0``. The delegation goes
    through the imported module so a test can patch ``telemetry.runtime_metrics``'s reader and be
    observed.
    """
    return runtime_metrics.read_cpu_temperature_c()


class PidSampler:
    """Sample one process's ``VmHWM``, the host's ``MemAvailable`` and the swap counters.

    Call :meth:`start`, let the daemon thread tick, then call :meth:`stop` for the summary. The
    first reading is taken synchronously by :meth:`start` and a final one by :meth:`stop`, so a
    terminated process or an instantly-stopped sampler still records at least one tick rather than
    racing a thread that never ran. Both synchronous readings count towards
    :attr:`PidTelemetry.sample_count`, which is why a start-then-stop with no intervening interval
    reports ``2`` rather than ``0``.
    """

    def __init__(
        self,
        pid: int,
        interval_s: float = SAMPLE_INTERVAL_SECONDS,
        proc_root: Path = PROC_ROOT,
    ):
        self.pid = pid
        self.interval_s = interval_s
        self.proc_root = Path(proc_root)
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._before_vmstat: dict[str, int] = {}
        self._peak_rss_bytes: int | None = None
        self._min_available_gib: float | None = None
        self._sample_count = 0

    def start(self) -> None:
        """Take the before-snapshot and the first reading, then start the daemon thread."""
        if self._thread is not None:
            raise RuntimeError("sampler already started")
        self._before_vmstat = self._snapshot_vmstat()
        self._tick()
        self._thread = threading.Thread(
            target=self._run,
            name=f"capability-telemetry-{self.pid}",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> PidTelemetry:
        """Stop the thread, take the final reading, and return the session summary.

        Raises ``RuntimeError("sampler was not started")`` when :meth:`start` was never called: a
        silent summary of zero samples would look like a successful measurement.
        """
        if self._thread is None:
            raise RuntimeError("sampler was not started")
        self._stop_event.set()
        self._thread.join(timeout=max(1.0, self.interval_s * 5))
        self._tick()
        after = self._snapshot_vmstat()
        page_bytes = page_size()
        peak = self._peak_rss_bytes
        return PidTelemetry(
            peak_rss_gib=None if peak is None else peak / GIBI,
            swap_in_gib=swap_delta_gib(self._before_vmstat, after, "pswpin", page_bytes),
            swap_out_gib=swap_delta_gib(self._before_vmstat, after, "pswpout", page_bytes),
            available_ram_gib=self._min_available_gib,
            sample_count=self._sample_count,
        )

    def readings(self) -> int:
        """Return the number of completed ticks so far."""
        return self._sample_count

    def _run(self) -> None:
        while not self._stop_event.wait(self.interval_s):
            self._tick()

    def _tick(self) -> None:
        """Take one reading: the memory peak, the available-RAM floor, and one completed tick.

        Each reader coalesces its own absence to ``None``, so a tick never raises and never lowers a
        recorded extreme to a fabricated value.
        """
        peak = vmhwm_bytes(self.pid, self.proc_root)
        if peak is not None and (self._peak_rss_bytes is None or peak > self._peak_rss_bytes):
            self._peak_rss_bytes = peak
        available = available_gib(self.proc_root)
        if available is not None and (
            self._min_available_gib is None or available < self._min_available_gib
        ):
            self._min_available_gib = available
        self._sample_count += 1

    def _snapshot_vmstat(self) -> dict[str, int]:
        """Return the vmstat counters, or ``{}`` when the file cannot be read.

        An empty snapshot makes every :func:`swap_delta_gib` absent, which is the correct reading
        for a counter that was never observed.
        """
        try:
            return read_vmstat(self.proc_root)
        except OSError:
            return {}
