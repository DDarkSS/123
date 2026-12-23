"""Проверки модели вибрации и передачи сигналов в журнал."""
import csv
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path

import helpdesk
import monitor


class MonitorTests(unittest.TestCase):
    def test_repeatable_series(self):
        rows = list(monitor.generate())
        self.assertEqual(rows, list(monitor.generate()))
        self.assertEqual(len(rows), 1440)
        self.assertEqual({(i, t) for i, t, _, _ in rows},
                         {(i, t) for i in range(1, 5) for t in range(360)})

    def test_threshold_and_single_alert(self):
        values = [3.1, 3.2, 3.0, 3.1, 3.2, 3.3, 3.4, 3.5]
        samples = [(1, t, v) for t, v in enumerate(values)]
        self.assertEqual(list(monitor.detect(samples, 3)), [(1, 5, 3.3)])

    def test_gap_and_separate_pumps(self):
        samples = [(1, 0, 3.1), (2, 0, 3.3), (1, 1, 3.2), (2, 1, 3.5),
                   (2, 2, 3.6), (1, 3, 3.3), (1, 4, 3.4), (1, 5, 3.5)]
        self.assertEqual(list(monitor.detect(samples, 3)), [(2, 2, 3.6), (1, 5, 3.5)])

    def test_four_series_lengths(self):
        rows = list(monitor.generate())
        expected = [(1, 13, 4, 9, 0, 0), (2, 5, 4, 1, 0, 1),
                    (3, 3, 3, 0, 1, 2), (5, 2, 2, 0, 2, 4)]
        self.assertEqual([monitor.evaluate(rows, k)[1] for k in (1, 2, 3, 5)], expected)

    def test_export_and_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with redirect_stdout(io.StringIO()):
                monitor.run(folder)
            with (folder / "alerts.csv").open(encoding="utf-8-sig", newline="") as stream:
                alerts = list(csv.reader(stream, delimiter=";"))[1:]
            self.assertEqual([(a[1], a[2]) for a in alerts],
                             [("Н-03", "09:22"), ("Н-01", "10:32"), ("Н-04", "11:47")])
            with closing(sqlite3.connect(folder / "simulation.db")) as db:
                self.assertEqual(helpdesk.records(db),
                                 [(int(a[0]), "Новая", "высокий", a[4], None) for a in alerts])


if __name__ == "__main__":
    unittest.main()
