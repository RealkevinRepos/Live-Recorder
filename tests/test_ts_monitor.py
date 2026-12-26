import unittest

from app.ts_monitor import TSMonitor, is_ts


def packet(counter, pid=256):
    return bytes((0x47, (pid >> 8) & 31, pid & 255, 0x10 | (counter & 15))) + bytes(184)


class TSMonitorTest(unittest.TestCase):
    def test_split_packets_and_continuity(self):
        monitor = TSMonitor()
        data = packet(15) + packet(0) + packet(2)
        output = monitor.feed(data[:100]) + monitor.feed(data[100:], final=True)
        self.assertEqual(output, data)
        self.assertEqual(monitor.stats["packets"], 3)
        self.assertEqual(monitor.stats["continuity_errors"], 1)

    def test_resynchronizes_after_junk(self):
        monitor = TSMonitor()
        data = b"junk" + b"".join(packet(i) for i in range(5))
        self.assertTrue(is_ts(data))
        self.assertEqual(monitor.feed(data, final=True), data[4:])
        self.assertEqual(monitor.stats["sync_losses"], 1)
        self.assertEqual(monitor.stats["discarded_bytes"], 4)


if __name__ == "__main__":
    unittest.main()
