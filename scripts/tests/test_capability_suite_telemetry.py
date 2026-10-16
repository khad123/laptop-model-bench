"""Tests for the capability runner's telemetry sampler.

Design references: §9.5 (the available-RAM floor is a *pre-run* reading), §9.7 (``VmHWM`` is the
kernel's own high-water mark), §9.8 (thermal is a disclosure) and §11 (the fit criterion divides by
the peak RSS). R48 binds every absence rule: a missing measurement is absent, never ``0.0``.

No test here reads this machine's real ``/proc`` or its hwmon/thermal sensors. Every ``/proc``
reading is taken from an injected ``proc_root``, and the temperature reader is patched through the
module the sampler delegates to.
"""

import dataclasses
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
import run_clean_baseline
import v12.runtime_metrics as runtime_metrics
from capability_suite import telemetry

#: Long enough that no background tick can fire between ``start()`` and ``stop()`` in a fast test,
#: so the two synchronous readings are the only ones taken. Joining is event-driven and immediate.
NO_TICK = 60.0


class FakeProc:
    """A writable fake ``/proc`` rooted in a temp directory."""

    def __init__(self, test):
        self._temp = tempfile.TemporaryDirectory()
        test.addCleanup(self._temp.cleanup)
        self.root = Path(self._temp.name)

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


def _status(vmhwm_kib, vmrss_kib=0):
    return f"Name:\tllama-server\nVmHWM:\t{vmhwm_kib} kB\nVmRSS:\t{vmrss_kib} kB\n"


def _meminfo(available_kib, total_kib=16384000):
    return f"MemTotal:       {total_kib} kB\nMemAvailable:   {available_kib} kB\n"


def _vmstat(pswpin, pswpout):
    return f"pswpin {pswpin}\npswpout {pswpout}\nnr_free_pages 100\n"


class IdentityTests(unittest.TestCase):
    def test_the_proc_parsers_are_the_frozen_modules_functions(self):
        # object identity: two implementations would drift (design §4)
        self.assertIs(telemetry.parse_meminfo, run_clean_baseline.parse_meminfo)
        self.assertIs(telemetry.parse_vmstat, run_clean_baseline.parse_vmstat)
        self.assertIs(telemetry.parse_vmhwm, run_clean_baseline.parse_vmhwm)
        self.assertIs(telemetry.page_size, run_clean_baseline.page_size)

    def test_the_temperature_reader_is_the_existing_one(self):
        self.assertIs(telemetry.runtime_metrics, runtime_metrics)
        self.assertIs(
            telemetry.runtime_metrics.read_cpu_temperature_c,
            runtime_metrics.read_cpu_temperature_c,
        )
        with mock.patch.object(
            telemetry.runtime_metrics, "read_cpu_temperature_c", return_value=(48.5, "patched")
        ) as reader:
            self.assertEqual(telemetry.cpu_temperature_c(), (48.5, "patched"))
        reader.assert_called_once_with()


class VmhwmTests(unittest.TestCase):
    def test_peak_rss_comes_from_vmhwm_not_a_vmrss_sample(self):
        fake = FakeProc(self)
        fake.write("4242/status", _status(1048576, vmrss_kib=8388608))
        sampler = telemetry.PidSampler(4242, interval_s=NO_TICK, proc_root=fake.root)
        sampler.start()
        result = sampler.stop()
        self.assertAlmostEqual(result.peak_rss_gib, 1048576 * 1024 / telemetry.GIBI, places=9)
        self.assertNotAlmostEqual(result.peak_rss_gib, 8388608 * 1024 / telemetry.GIBI)

    def test_peak_rss_is_taken_from_the_server_pid(self):
        fake = FakeProc(self)
        fake.write("4242/status", _status(1048576))
        fake.write("1/status", _status(4194304))
        sampler = telemetry.PidSampler(4242, interval_s=NO_TICK, proc_root=fake.root)
        sampler.start()
        result = sampler.stop()
        self.assertAlmostEqual(result.peak_rss_gib, 1048576 * 1024 / telemetry.GIBI, places=9)

    def test_a_process_that_exits_before_the_first_reading_yields_absent_not_zero(self):
        fake = FakeProc(self)
        sampler = telemetry.PidSampler(999999, interval_s=NO_TICK, proc_root=fake.root)
        sampler.start()
        result = sampler.stop()
        self.assertIsNone(result.peak_rss_gib)
        self.assertNotEqual(result.peak_rss_gib, 0.0)

    def test_peak_rss_is_never_decreased_by_a_later_reading(self):
        fake = FakeProc(self)
        fake.write("4242/status", _status(100))
        sampler = telemetry.PidSampler(4242, interval_s=NO_TICK, proc_root=fake.root)
        sampler.start()
        fake.write("4242/status", _status(50))
        result = sampler.stop()
        self.assertAlmostEqual(result.peak_rss_gib, 100 * 1024 / telemetry.GIBI, places=12)


class SwapDeltaTests(unittest.TestCase):
    def test_a_delta_is_pages_times_page_bytes(self):
        self.assertAlmostEqual(
            telemetry.swap_delta_gib({"pswpin": 0}, {"pswpin": 4096}, "pswpin", 4096),
            4096 * 4096 / telemetry.GIBI,
            places=9,
        )

    def test_an_absent_counter_yields_absent_not_zero(self):
        self.assertIsNone(telemetry.swap_delta_gib({}, {"pswpin": 10}, "pswpin", 4096))
        self.assertIsNone(telemetry.swap_delta_gib({"pswpin": 10}, {}, "pswpin", 4096))

    def test_a_counter_that_went_backwards_yields_absent_not_a_negative(self):
        self.assertIsNone(
            telemetry.swap_delta_gib({"pswpout": 900}, {"pswpout": 10}, "pswpout", 4096)
        )

    def test_swap_out_is_recorded_although_it_is_never_a_verdict_input(self):
        fake = FakeProc(self)
        fake.write("vmstat", _vmstat(0, 0))
        sampler = telemetry.PidSampler(4242, interval_s=NO_TICK, proc_root=fake.root)
        sampler.start()
        fake.write("vmstat", _vmstat(4096, 2048))
        result = sampler.stop()
        page_bytes = telemetry.page_size()
        self.assertIsNotNone(result.swap_out_gib)
        self.assertAlmostEqual(result.swap_out_gib, 2048 * page_bytes / telemetry.GIBI, places=9)
        self.assertAlmostEqual(result.swap_in_gib, 4096 * page_bytes / telemetry.GIBI, places=9)


class AvailableRamTests(unittest.TestCase):
    def test_available_ram_is_the_minimum_observed(self):
        fake = FakeProc(self)
        fake.write("meminfo", _meminfo(8 * 1024 * 1024))
        sampler = telemetry.PidSampler(4242, interval_s=NO_TICK, proc_root=fake.root)
        sampler.start()
        fake.write("meminfo", _meminfo(2 * 1024 * 1024))
        result = sampler.stop()
        self.assertAlmostEqual(result.available_ram_gib, 2.0, places=9)

    def test_an_unreadable_meminfo_yields_absent_not_zero(self):
        fake = FakeProc(self)
        self.assertIsNone(telemetry.available_gib(fake.root))
        self.assertNotEqual(telemetry.available_gib(fake.root), 0.0)

    def test_a_kernel_that_does_not_report_memavailable_yields_absent_not_zero(self):
        fake = FakeProc(self)
        fake.write("meminfo", "MemTotal:       16384000 kB\n")
        self.assertIsNone(telemetry.available_gib(fake.root))

    def test_the_read_wrappers_inject_the_proc_root(self):
        fake = FakeProc(self)
        fake.write("meminfo", _meminfo(4194304))
        fake.write("vmstat", _vmstat(7, 9))
        self.assertEqual(telemetry.read_meminfo(fake.root)["MemAvailable"], 4194304)
        self.assertEqual(telemetry.read_vmstat(fake.root), {"pswpin": 7, "pswpout": 9, "nr_free_pages": 100})


class TemperatureTests(unittest.TestCase):
    def test_temperature_is_absent_when_no_sensor_exists(self):
        with mock.patch.object(
            telemetry.runtime_metrics, "read_cpu_temperature_c", return_value=(None, None)
        ):
            value, label = telemetry.cpu_temperature_c()
        self.assertIsNone(value)
        self.assertIsNone(label)
        self.assertNotEqual(value, 0.0)

    def test_the_sensor_label_is_carried_beside_the_value(self):
        with mock.patch.object(
            telemetry.runtime_metrics,
            "read_cpu_temperature_c",
            return_value=(57.25, "coretemp: Package id 0"),
        ):
            self.assertEqual(
                telemetry.cpu_temperature_c(), (57.25, "coretemp: Package id 0")
            )


class SamplerTests(unittest.TestCase):
    def test_the_sampler_stops_and_returns_without_leaking_a_thread(self):
        fake = FakeProc(self)
        fake.write("4242/status", _status(1048576))
        before = threading.active_count()
        sampler = telemetry.PidSampler(4242, interval_s=0.01, proc_root=fake.root)
        sampler.start()
        self.assertIsInstance(sampler.stop(), telemetry.PidTelemetry)
        self.assertEqual(threading.active_count(), before)

    def test_a_stop_without_a_start_raises_rather_than_reporting_absent_data(self):
        sampler = telemetry.PidSampler(4242, interval_s=NO_TICK, proc_root=FakeProc(self).root)
        with self.assertRaises(RuntimeError):
            sampler.stop()

    def test_the_sample_count_counts_completed_ticks(self):
        fake = FakeProc(self)
        fake.write("4242/status", _status(1048576))
        sampler = telemetry.PidSampler(4242, interval_s=NO_TICK, proc_root=fake.root)
        self.assertEqual(sampler.readings(), 0)
        sampler.start()
        result = sampler.stop()
        self.assertEqual(sampler.readings(), 2)
        self.assertEqual(result.sample_count, 2)

    def test_the_telemetry_record_is_frozen(self):
        result = telemetry.PidTelemetry(None, None, None, None, 0)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            result.peak_rss_gib = 1.0


if __name__ == "__main__":
    unittest.main()
