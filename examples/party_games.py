"""Ведущий трёх игр. !fashion, !dance или !mafia открывают набор. Боту достаточно обычных прав чата и эмоций."""

from __future__ import annotations

import asyncio
import random
from pathlib import Path

from slayrisebot import Bot, Context, Game, Progress, Quest, ResponseError, User, command

TITLES = {"fashion": "Показ мод", "dance": "Танцевальный батл", "mafia": "Мафия"}
MOVES = (("emote-wave", "приветствие"), ("emote-bow", "поклон"), ("emote-celebrate", "праздник"))
QUESTS = (
    Quest("Звезда подиума", "fashion", 1, 5),
    Quest("В ритме", "dance", 3, 20),
    Quest("Ночной дозор", "mafia", 2, 15),
)


class PartyBot(Bot):
    """Один матч в комнате. Голоса и роли живут только до конца матча."""

    def __init__(self, path: str | Path = "party.sqlite3") -> None:
        super().__init__()
        self.progress = Progress(path, QUESTS)
        self.rng = random.Random()
        self.mafia_id: str | None = None
        self.expected: str | None = None
        self.attempted: set[str] = set()

    @command("fashion", aliases=("dance", "mafia"), description="!fashion, !dance или !mafia — начать игру")
    async def open_game(self, ctx: Context) -> None:
        if self.sessions.game is not None or ctx.user.id not in self.room:
            return
        name = ctx.text[1:].split()[0].casefold()
        game = Game(name, capacity=8)
        game.join(ctx.user)
        self.sessions.play(game, self.host)

    @command("join", description="вступить в игру")
    async def join_game(self, ctx: Context) -> None:
        game = self.sessions.game
        if game and ctx.user.id in self.room and game.join(ctx.user):
            await ctx.api.whisper(ctx.user.id, f"Ты в игре «{TITLES[game.name]}»!")

    @command("stopgame", owner_only=True, description="остановить игру")
    async def stop_game(self, ctx: Context) -> None:
        if self.sessions.game:
            self.sessions.cancel_game()
            await self.api.chat("Игра остановлена владельцем комнаты.")

    @command("vote", description="!vote @имя — голос шёпотом боту")
    async def vote(self, ctx: Context) -> None:
        game = self.sessions.game
        if not ctx.whisper or not game or game.phase not in ("vote", "day", "night"):
            return
        if game.phase == "night" and ctx.user.id != self.mafia_id:
            return
        name = (ctx.arg(0) or "").lstrip("@").casefold()
        for uid, player in game.players.items():
            if player.username.casefold() == name:
                game.vote(ctx.user.id, uid)
                return

    async def on_emote(self, user: User, emote_id: str, receiver: User | None) -> None:
        game = self.sessions.game
        if not game or game.phase != "repeat" or user.id not in game.players or user.id in self.attempted:
            return
        self.attempted.add(user.id)
        if emote_id == self.expected:
            game.scores[user.id] += 1

    @command("quests", cooldown=(1, 10), description="прогресс заданий и достижения")
    async def quests(self, ctx: Context) -> None:
        score, stats, earned = await self.progress.profile(ctx.user.id)
        rows = [f"Очки: {score}. Победы:"]
        for quest in self.progress.quests:
            mark = "✓" if quest.name in earned else f"{stats.get(quest.event, 0)}/{quest.target}"
            rows.append(f"{TITLES[quest.event]} — {quest.name} {mark}")
        await self.api.whisper(ctx.user.id, "\n".join(rows))

    @command("top", cooldown=(1, 10), description="пять лидеров комнаты")
    async def top(self, ctx: Context) -> None:
        rows = [f"@{name} — {score}" for name, score in await self.progress.top(5)]
        await self.api.whisper(ctx.user.id, "\n".join(rows) or "Первая победа ещё впереди!")

    async def pause(self, seconds: int) -> None:
        """В тестах часы заменяются управляемой паузой."""
        await asyncio.sleep(seconds)

    async def host(self, game: Game) -> None:
        minimum = 4 if game.name == "mafia" else 2
        try:
            await self.api.chat(f"{TITLES[game.name]}! Напиши !join за 20 секунд. Нужно от {minimum} до {game.capacity} игроков.")
            await self.pause(20)
            game.begin("start")
            if len(game.players) < minimum:
                await self.api.chat("Мало участников. Соберёмся в другой раз!")
                return
            if game.name == "fashion":
                winners = await self.fashion(game)
            elif game.name == "dance":
                winners = await self.dance(game)
            else:
                winners = await self.mafia(game)
            game.begin("finished")
            if not winners:
                await self.api.chat("Раунд без победителя. Очки не начислены.")
                return
            unlocked = await self.progress.record(game.id, game.name, winners, points=10)
            names = ", ".join("@" + user.username for user in winners)
            await self.api.chat(f"Победа! {names}. По 10 очков. Задания — !quests, рейтинг — !top.")
            for uid, titles in unlocked.items():
                if uid in game.players:
                    await self.api.whisper(uid, "Новое достижение! " + ", ".join(titles))
        finally:
            self.mafia_id = self.expected = None
            self.attempted.clear()

    async def fashion(self, game: Game) -> list[User]:
        theme = self.rng.choice(("Ночной неон", "Бал вампиров", "Космическая премьера", "Диско на льду"))
        game.begin("dress")
        await self.api.chat(f"Тема — {theme}. У вас 90 секунд на образ. Затем по очереди покажите его в центре комнаты.")
        await self.pause(90)
        game.begin("show")
        for player in list(game.players.values()):
            if len(game.players) < 2:
                return []
            if player.id in game.players:
                await self.api.chat(f"@{player.username}, твой выход! Покажи образ и любимую эмоцию за 8 секунд.")
                await self.pause(8)
        game.begin("vote")
        await self.api.chat("Участники, выберите чужой образ. Шёпотом мне !vote @имя. Время — 20 секунд.")
        await self.pause(20)
        leaders = game.leaders()
        return leaders if len(leaders) == 1 and len(game.votes) >= 2 else []

    async def dance(self, game: Game) -> list[User]:
        await self.api.chat("Повтори мою эмоцию за 10 секунд! Три раунда. Засчитывается только первая попытка.")
        for move, label in self.rng.sample(MOVES, len(MOVES)):
            if len(game.players) < 2:
                return []
            game.begin("demo")
            await self.api.chat(f"Повтори за мной — {label}!")
            await self.api.emote(move)
            self.expected = move
            self.attempted.clear()
            game.begin("repeat")
            await self.pause(10)
        best = max(game.scores.values(), default=0)
        return [u for u in game.players.values() if game.scores[u.id] == best] if best and len(game.players) >= 2 else []

    async def mafia(self, game: Game) -> list[User]:
        game.begin("roles")
        mafia = self.rng.choice(list(game.players.values()))
        self.mafia_id = mafia.id
        for uid in list(game.players):
            if uid in game.players:
                role = "Ты мафия. Ночью шепни мне !vote @имя." if uid == mafia.id else "Ты мирный житель. Вычисли мафию!"
                try:
                    await self.api.whisper(uid, role)
                except ResponseError:
                    await self.api.chat("Игра отменена. Для тайных ролей разрешите шёпот от бота.")
                    return []
        # Даже при ничьих и пропусках игра не длится бесконечно.
        for _ in range(len(game.players)):
            if mafia.id not in game.players or len(game.players) < 3:
                return []
            game.begin("day")
            alive = ", ".join(u.username for u in game.players.values())
            await self.api.chat(f"День. В игре {alive}. Обсудите и шепните мне !vote @имя за 30 секунд.")
            await self.pause(30)
            if mafia.id not in game.players or len(game.players) < 3:
                return []
            leaders = game.leaders()
            if len(leaders) == 1 and len(game.votes) >= 2:
                eliminated = leaders[0]
                game.leave(eliminated.id)
                await self.api.chat(f"Город выбрал @{eliminated.username}.")
                if eliminated.id == mafia.id:
                    return list(game.players.values())
                if len(game.players) == 2:
                    return [mafia] if mafia.id in game.players else []
            else:
                await self.api.chat("Нет решения. Сегодня никто не выбывает.")
            game.begin("night")
            await self.api.chat("Ночь. У мафии 15 секунд на тайный выбор.")
            await self.pause(15)
            if mafia.id not in game.players or len(game.players) < 3:
                return []
            if target := game.votes.get(mafia.id):
                victim = game.players[target]
                game.leave(target)
                await self.api.chat(f"Ночью выбыл @{victim.username}.")
                if len(game.players) == 2:
                    return [mafia] if mafia.id in game.players else []
            else:
                await self.api.chat("Этой ночью все уцелели.")
        return []


if __name__ == "__main__":
    PartyBot().start()
