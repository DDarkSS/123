"""Проверки на изолированной базе в оперативной памяти."""
import sqlite3
import unittest

import helpdesk as app


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute(app.SCHEMA)

    def test_create(self):
        number = app.add(self.db, "  Шум насоса  ", "высокий")
        self.assertEqual(app.records(self.db), [(number, "Новая", "высокий", "Шум насоса", None)])

    def test_invalid_title(self):
        for text in (" \t ", "а" * 161):
            with self.assertRaises(ValueError):
                app.add(self.db, text)
        self.assertEqual(app.records(self.db), [])

    def test_invalid_priority(self):
        with self.assertRaises(ValueError):
            app.add(self.db, "Шум насоса", "срочно")

    def test_lifecycle(self):
        number = app.add(self.db, "Проверить вибрацию насоса Н-03")
        app.advance(self.db, number)
        self.assertEqual(app.records(self.db)[0][1], "В работе")
        app.advance(self.db, number, "Проверено крепление насоса")
        row = self.db.execute("SELECT status, resolution, closed_at FROM tickets").fetchone()
        self.assertEqual(row[:2], ("Закрыта", "Проверено крепление насоса"))
        self.assertIsNotNone(row[2])
        with self.assertRaises(ValueError):
            app.advance(self.db, number)

    def test_skip_start(self):
        number = app.add(self.db, "Проверка")
        with self.assertRaises(ValueError):
            app.advance(self.db, number, "Проверено")
        self.assertEqual(app.records(self.db)[0][1], "Новая")

    def test_empty_resolution(self):
        number = app.add(self.db, "Проверка")
        app.advance(self.db, number)
        with self.assertRaises(ValueError):
            app.advance(self.db, number, " ")
        self.assertEqual(app.records(self.db)[0][1], "В работе")

    def test_unknown_id(self):
        with self.assertRaisesRegex(ValueError, "не найдена"):
            app.advance(self.db, 99)

    def test_filter(self):
        app.demo(self.db)
        self.assertEqual([row[0] for row in app.records(self.db, "В работе")], [2, 5])

    def test_summary(self):
        app.demo(self.db)
        self.assertEqual(app.stats(self.db), {"Новая": 3, "В работе": 2, "Закрыта": 1})
        app.advance(self.db, 1)
        app.advance(self.db, 1, "Проверено крепление насоса")
        self.assertEqual(app.stats(self.db), dict.fromkeys(app.STATES, 2))

    def test_repeat_demo(self):
        app.demo(self.db)
        with self.assertRaises(ValueError):
            app.demo(self.db)
        self.assertEqual(len(app.records(self.db)), 6)


if __name__ == "__main__":
    unittest.main()
