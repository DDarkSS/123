"""Модель наблюдения за четырьмя насосами. Использует только стандартную библиотеку."""
import csv
from contextlib import closing
from pathlib import Path
from random import Random
import sqlite3

import helpdesk

# Номер насоса, смещение от 08:00 в минутах, длительность в минутах
EVENTS = [(3, 80, 12), (1, 150, 8), (4, 225, 4), (2, 300, 2)]
NOISE = [(i, t + 5*i, 1) for i in range(1, 5) for t in (40, 310)] + [(1, 185, 2)]
LIMIT = 3.0
DURATION = 360


def clock(t):
    return f"{8 + t // 60:02d}:{t % 60:02d}"


def name(i):
    return f"Н-{i:02d}"


def contains(intervals, i, t):
    return any(p == i and start <= t < start + length for p, start, length in intervals)


def generate():
    rng = Random(52)
    for t in range(DURATION):
        for i in range(1, 5):
            event = contains(EVENTS, i, t)
            spike = contains(NOISE, i, t)
            base = 1.4 + 0.1*i
            value = base + rng.uniform(-0.15, 0.15) + (2 if event or spike else 0)
            label = 'событие' if event else 'помеха' if spike else 'фон'
            yield i, t, round(value, 2), label


def detect(samples, k, limit=LIMIT):
    """На вход поступают только номер, минута и СКЗ. Разрыв сбрасывает счётчик."""
    streak = {}
    last = {}
    for i, t, v in samples:
        if last.get(i) != t - 1:
            streak[i] = 0
        last[i] = t
        streak[i] = streak[i] + 1 if v > limit else 0
        if streak[i] == k:
            yield i, t, v


def evaluate(rows, k):
    alerts = list(detect(((i, t, v) for i, t, v, _ in rows), k))
    hits = {event for event in EVENTS if any(contains([event], i, t) for i, t, _ in alerts)}
    return alerts, (k, len(alerts), len(hits), len(alerts)-len(hits), len(EVENTS)-len(hits), k-1)


def save(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(header)
        writer.writerows(rows)


def run(folder):
    folder.mkdir(exist_ok=True, parents=True)
    data = list(generate())
    save(folder / "samples.csv", ["Насос", "Время", "СКЗ, мм/с", "Метка"],
         ((name(i), clock(t), f"{v:.2f}".replace(".", ","), label) for i, t, v, label in data))
    metrics = [evaluate(data, k)[1] for k in (1, 2, 3, 5)]
    save(folder / "metrics.csv", ["Серия", "Заявки", "Верные", "Ложные", "Пропуски", "Задержка, мин"], metrics)
    for m in metrics:
        print("k=%d, заявок %d, верных %d, ложных %d, пропусков %d, задержка %d мин" % m)
    alerts, _ = evaluate(data, 3)
    records = []
    # Строим новую модельную базу в памяти. Рабочий журнал остаётся без изменений.
    with closing(sqlite3.connect(":memory:")) as db, db:
        db.execute(helpdesk.SCHEMA)
        for i, t, value in alerts:
            title = f"Проверить вибрацию насоса {name(i)}"
            num = helpdesk.add(db, title, "высокий")
            records.append((num, name(i), clock(t), f"{value:.2f}".replace(".", ","), title, "Новая"))
        print(helpdesk.stats(db))
        with closing(sqlite3.connect(folder / 'simulation.db')) as out:
            db.commit()
            db.backup(out)
    save(folder / "alerts.csv", ["Номер", "Насос", "Время сигнала", "СКЗ, мм/с", "Тема", "Статус"], records)
    for row in records:
        print(*row)


if __name__ == "__main__":
    run(Path(__file__).resolve().parent / "results")
