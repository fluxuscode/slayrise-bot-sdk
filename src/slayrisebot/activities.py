"""Персональные диалоги и общая игра. Все события остаются в процессе бота."""

from __future__ import annotations

import asyncio
import math
from collections import Counter
from collections.abc import Awaitable, Callable
from uuid import uuid4

from .models import ChatEvent, User


class Dialog:
    """Один диалог на игрока. Принимает только его шёпот без префикса команды."""

    def __init__(self, user: User) -> None:
        self.user = user
        self._answers: asyncio.Queue[str] = asyncio.Queue(4)

    async def answer(self, timeout: float = 30) -> str:
        """Получить следующую реплику или вызвать TimeoutError."""
        return await asyncio.wait_for(self._answers.get(), timeout)

    def offer(self, message: str) -> None:
        """Принять реплику без ожидания, пропустив лишние при переполнении."""
        if not self._answers.full():
            self._answers.put_nowait(message)


class Game:
    """Регистрация, фазы, голоса и очки одного матча. Идентификаторы игроков стабильны при смене имени."""

    def __init__(self, name: str, capacity: int = 12) -> None:
        if not 1 <= capacity <= 100:
            raise ValueError("capacity должен быть от 1 до 100")
        self.id = uuid4().hex
        self.name = name
        self.phase = "lobby"
        self.capacity = capacity
        self.players: dict[str, User] = {}
        self.scores: Counter[str] = Counter()
        self.votes: dict[str, str] = {}

    def join(self, user: User) -> bool:
        """Принять одного игрока до начала матча."""
        if self.phase != "lobby" or user.id in self.players or len(self.players) >= self.capacity:
            return False
        self.players[user.id] = user
        return True

    def leave(self, user_id: str) -> None:
        """Убрать игрока и связанные с ним голоса."""
        if self.players.pop(user_id, None) is not None:
            self.scores.pop(user_id, None)
            self.votes = {k: v for k, v in self.votes.items() if user_id not in (k, v)}

    def begin(self, phase: str) -> None:
        """Перейти к следующей фазе со свежим бюллетенем."""
        self.phase = phase
        self.votes.clear()

    def vote(self, voter: str, target: str) -> bool:
        """Один голос участника за другого игрока в текущей фазе."""
        if voter == target or voter in self.votes or voter not in self.players or target not in self.players:
            return False
        self.votes[voter] = target
        return True

    def leaders(self) -> list[User]:
        """Вернуть всех лидеров с положительным числом голосов."""
        counts = Counter(self.votes.values())
        best = max(counts.values(), default=0)
        return [self.players[key] for key, n in counts.items() if n == best]


class Sessions:
    """Ограниченные по числу и времени фоновые сценарии одного подключения."""

    def __init__(self, report: Callable[[Exception], Awaitable[None]], max_dialogs: int = 64) -> None:
        self._report = report
        self.max_dialogs = max_dialogs
        self._dialogs: dict[str, Dialog] = {}
        self._jobs: dict[str | None, asyncio.Task[None]] = {}
        self.game: Game | None = None

    def dialog(self, user: User, run: Callable[[Dialog], Awaitable[None]], *, timeout: float = 120) -> bool:
        """Запустить независимый диалог. При занятом слоте вернуть False без создания корутины."""
        if user.id in self._jobs or len(self._dialogs) >= self.max_dialogs:
            return False
        dialog = Dialog(user)
        self._start(user.id, lambda: run(dialog), timeout)
        self._dialogs[user.id] = dialog
        return True

    def play(self, game: Game, run: Callable[[Game], Awaitable[None]], *, timeout: float = 600) -> bool:
        """Зарезервировать единственный слот общей игры до возврата из run или отмены."""
        if None in self._jobs:
            return False
        self._start(None, lambda: run(game), timeout)
        self.game = game
        return True

    def _start(self, key: str | None, run: Callable[[], Awaitable[None]], timeout: float) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Нужно положительное конечное время ожидания")

        async def worker() -> None:
            try:
                async with asyncio.timeout(timeout):
                    await run()
            except TimeoutError:
                return
            except Exception as error:
                await self._report(error)

        def release(task: asyncio.Task[None]) -> None:
            if self._jobs.get(key) is task:
                del self._jobs[key]
                if key is None:
                    self.game = None
                else:
                    self._dialogs.pop(key, None)

        task = asyncio.create_task(worker())
        self._jobs[key] = task
        task.add_done_callback(release)

    def _feed(self, event: ChatEvent) -> None:
        if event.whisper and not event.message.startswith("!") and (dialog := self._dialogs.get(event.user.id)):
            dialog.offer(event.message)

    def leave(self, user_id: str) -> None:
        """Отменить диалог и исключить игрока из матча при выходе."""
        if self.game:
            self.game.leave(user_id)
        if task := self._jobs.get(user_id):
            task.cancel()

    def cancel_game(self) -> None:
        """Остановить текущую игру, сохранив личные диалоги."""
        if task := self._jobs.get(None):
            task.cancel()

    async def close(self) -> None:
        """Отменить сценарии и дождаться их завершения перед новой сессией."""
        tasks = list(self._jobs.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
