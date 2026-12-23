"""Журнал заявок службы эксплуатации."""
import argparse
import sqlite3
from contextlib import closing

PRIORITIES = ("низкий", "обычный", "высокий")
STATES = ("Новая", "В работе", "Закрыта")

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 160),
    priority TEXT NOT NULL CHECK(priority IN ('низкий', 'обычный', 'высокий')),
    status TEXT NOT NULL DEFAULT 'Новая'
        CHECK(status IN ('Новая', 'В работе', 'Закрыта')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    closed_at TEXT,
    resolution TEXT,
    CHECK (
        (status = 'Закрыта' AND closed_at IS NOT NULL AND resolution IS NOT NULL
         AND length(trim(resolution)) BETWEEN 1 AND 300)
        OR (status <> 'Закрыта' AND closed_at IS NULL AND resolution IS NULL)
    )
)
"""


def clean(value, limit):
    value = " ".join(value.split())
    if not 1 <= len(value) <= limit:
        raise ValueError(f"Длина текста должна быть от 1 до {limit} символов.")
    return value


def add(db, title, priority="обычный"):
    if priority not in PRIORITIES:
        raise ValueError("Допустимый приоритет — " + ", ".join(PRIORITIES))
    return db.execute(
        "INSERT INTO tickets (title, priority) VALUES (?, ?)",
        (clean(title, 160), priority),
    ).lastrowid


def advance(db, number, resolution=None):
    if resolution is None:
        result = db.execute(
            "UPDATE tickets SET status='В работе' WHERE id=? AND status='Новая'",
            (number,),
        )
    else:
        result = db.execute(
            """UPDATE tickets SET status='Закрыта', resolution=?, closed_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='В работе'""",
            (clean(resolution, 300), number),
        )
    if not result.rowcount:
        row = db.execute("SELECT status FROM tickets WHERE id=?", (number,)).fetchone()
        if not row:
            raise ValueError(f"Заявка №{number} не найдена.")
        raise ValueError(f"Операция недоступна для статуса «{row[0]}».")


def records(db, status=None):
    sql = "SELECT id, status, priority, title, resolution FROM tickets"
    args = ()
    if status is not None:
        if status not in STATES:
            raise ValueError("Допустимый статус — " + ", ".join(STATES))
        sql += " WHERE status=?"
        args = (status,)
    return db.execute(sql + " ORDER BY id", args).fetchall()


def stats(db):
    result = dict.fromkeys(STATES, 0)
    result.update(db.execute("SELECT status, COUNT(*) FROM tickets GROUP BY status"))
    return result


def demo(db):
    if db.execute("SELECT 1 FROM tickets LIMIT 1").fetchone():
        raise ValueError("Для демонстрации нужна пустая база. Укажите другой файл через --db.")
    add(db, "Проверить вибрацию насоса Н-03", "высокий")
    add(db, "Осмотреть уплотнение насоса Н-02", "обычный")
    add(db, "Проверить манометр насоса Н-01", "обычный")
    add(db, "Обновить маркировку насоса Н-04", "низкий")
    add(db, "Проверить нагрев подшипника насоса Н-05", "высокий")
    add(db, "Проверить состояние муфты насоса Н-06", "низкий")
    for number in (2, 5, 6):
        advance(db, number)
    advance(db, 6, "Муфта осмотрена, повреждений нет")


def main():
    parser = argparse.ArgumentParser(
        description="Журнал заявок службы эксплуатации",
        usage="%(prog)s [--db ФАЙЛ] КОМАНДА [АРГУМЕНТЫ]",
        add_help=False,
    )
    parser._optionals.title = "Параметры"
    parser.add_argument("-h", "--help", action="help", help="показать справку")
    parser.add_argument("--db", default="tickets.db", help="файл базы (по умолчанию tickets.db)")
    commands = parser.add_subparsers(dest="command", title="Команды", required=True, metavar="")
    commands.add_parser("demo", help="записать шесть примеров в пустую базу")
    commands.add_parser("stats", help="показать количество заявок по статусам")
    listing = commands.add_parser("list", help="вывести список, при желании указать статус")
    listing.add_argument("status", nargs="?", metavar="СТАТУС")
    adding = commands.add_parser("add", help="указать тему и приоритет заявки")
    adding.add_argument("title", metavar="ТЕМА")
    adding.add_argument("priority", nargs="?", default="обычный", metavar="ПРИОРИТЕТ")
    start = commands.add_parser("start", help="взять заявку в работу по номеру")
    start.add_argument("number", type=int, metavar="НОМЕР")
    finish = commands.add_parser("close", help="указать номер и решение для закрытия")
    finish.add_argument("number", type=int, metavar="НОМЕР")
    finish.add_argument("resolution", metavar="РЕШЕНИЕ")
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.db)) as db, db:
            db.execute(SCHEMA)
            if args.command == "demo":
                demo(db)
                message = "Добавлено 6 демонстрационных заявок."
            elif args.command == "add":
                number = add(db, args.title, args.priority)
                message = f"Создана заявка №{number}."
            elif args.command == "start":
                advance(db, args.number)
                message = f"Заявка №{args.number} принята в работу."
            elif args.command == "close":
                advance(db, args.number, args.resolution)
                message = f"Заявка №{args.number} закрыта."
            elif args.command == "list":
                rows = records(db, args.status)
                lines = ["№   Статус     Приоритет  Тема"] if rows else ["Заявок нет."]
                for num, status, priority, title, resolution in rows:
                    lines.append(f"{num:<3} {status:<10} {priority:<10} {title}")
                    if resolution:
                        lines.append(f"    Решение — {resolution}")
                message = "\n".join(lines)
            else:
                counts = stats(db)
                lines = [f"{state} — {count}" for state, count in counts.items()]
                lines.append(f"Всего — {sum(counts.values())}")
                message = "\n".join(lines)
        print(message)
    except (ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Ошибка. {error}\n")


if __name__ == "__main__":
    main()
