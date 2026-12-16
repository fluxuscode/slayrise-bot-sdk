"""Локальный прогресс для одного бота и комнаты. Один файл SQLite на пространство наград."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Callable, Iterable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .models import User


@dataclass(frozen=True, slots=True)
class Quest:
    """Однократная награда за заданное число событий одного вида."""

    name: str
    """Постоянное уникальное имя достижения."""
    event: str
    """Вид события, например dance_win."""
    target: int
    """Сколько событий нужно собрать."""
    bonus: int = 0
    """Бонус к локальному рейтингу."""

    def __post_init__(self) -> None:
        if not self.name or not self.event or self.target < 1 or self.bonus < 0:
            raise ValueError("Проверьте имя, событие, цель и награду")


class Progress:
    """Очки, квесты и рейтинг без обращения к игре. Один вызов record на всю группу."""

    def __init__(self, path: str | Path, quests: Iterable[Quest] = ()) -> None:
        self.path = Path(path)
        self.quests = tuple(quests)
        if len({q.name for q in self.quests}) != len(self.quests):
            raise ValueError("Названия достижений должны быть уникальны")
        self._lock = asyncio.Lock()

    def _transaction[T](self, action: Callable[[sqlite3.Connection], T]) -> T:
        with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS players(uid TEXT PRIMARY KEY, name TEXT NOT NULL, score INTEGER NOT NULL);
                CREATE INDEX IF NOT EXISTS leaders ON players(score DESC, uid);
                CREATE TABLE IF NOT EXISTS stats(uid TEXT, kind TEXT, n INTEGER NOT NULL, PRIMARY KEY(uid,kind));
                CREATE TABLE IF NOT EXISTS earned(uid TEXT, quest TEXT, PRIMARY KEY(uid,quest));
            """)
            return action(db)

    async def _run[T](self, action: Callable[[sqlite3.Connection], T]) -> T:
        async with self._lock:
            return await asyncio.to_thread(self._transaction, action)

    async def record(self, event_id: str, kind: str, users: Iterable[User], *, points: int = 1) -> dict[str, list[str]]:
        """Записать результат один раз по уникальному ID. Возвращает новые достижения по ID игрока."""
        players = {u.id: u.username for u in users}
        if not event_id or not kind or points < 0:
            raise ValueError("Проверьте идентификатор, событие и очки")
        if not players:
            return {}

        def write(db: sqlite3.Connection) -> dict[str, list[str]]:
            if not db.execute("INSERT OR IGNORE INTO events VALUES (?)", (event_id,)).rowcount:
                return {}
            db.executemany(
                "INSERT INTO players VALUES (?,?,?) ON CONFLICT(uid) DO UPDATE SET name=excluded.name, score=score+excluded.score",
                ((uid, name, points) for uid, name in players.items()),
            )
            db.executemany(
                "INSERT INTO stats VALUES (?,?,1) ON CONFLICT(uid,kind) DO UPDATE SET n=n+1",
                ((uid, kind) for uid in players),
            )
            unlocked: dict[str, list[str]] = {}
            for quest in self.quests:
                if quest.event != kind:
                    continue
                for uid in players:
                    result = db.execute(
                        "INSERT OR IGNORE INTO earned SELECT uid,? FROM stats WHERE uid=? AND kind=? AND n>=?",
                        (quest.name, uid, kind, quest.target),
                    )
                    if result.rowcount:
                        db.execute("UPDATE players SET score=score+? WHERE uid=?", (quest.bonus, uid))
                        unlocked.setdefault(uid, []).append(quest.name)
            return unlocked

        return await self._run(write)

    async def profile(self, user_id: str) -> tuple[int, dict[str, int], list[str]]:
        """Очки, счётчики событий и полученные достижения игрока."""

        def read(db: sqlite3.Connection) -> tuple[int, dict[str, int], list[str]]:
            db.execute("BEGIN")
            row = db.execute("SELECT score FROM players WHERE uid=?", (user_id,)).fetchone()
            counts = dict(db.execute("SELECT kind,n FROM stats WHERE uid=?", (user_id,)))
            earned = [r[0] for r in db.execute("SELECT quest FROM earned WHERE uid=? ORDER BY quest", (user_id,))]
            return (int(row[0]) if row else 0, counts, earned)

        return await self._run(read)

    async def top(self, limit: int = 10) -> list[tuple[str, int]]:
        """Получить имена и очки лидеров, при равенстве порядок стабилен."""
        if not 1 <= limit <= 100:
            raise ValueError("Размер рейтинга должен быть от 1 до 100")

        def read(db: sqlite3.Connection) -> list[tuple[str, int]]:
            return list(db.execute("SELECT name,score FROM players ORDER BY score DESC,uid LIMIT ?", (limit,)))

        return await self._run(read)
