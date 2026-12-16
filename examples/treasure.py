"""Настройте центры зон под свою комнату. Найдите маяк, затем сундук. Один зачёт в сутки."""

from datetime import UTC, datetime
from pathlib import Path

from slayrisebot import Bot, Context, Progress, Quest, SessionMetadata, User, command


class TreasureBot(Bot):
    def __init__(self, path: str | Path = "treasure.sqlite3") -> None:
        super().__init__()
        self.progress = Progress(path, [Quest("Следопыт", "treasure", 3, 25)])
        self.searching: set[str] = set()
        self.keys: set[str] = set()
        self.zones.add("beacon", x=3, z=2, radius=1, on_enter=self.beacon)
        self.zones.add("chest", x=8, z=6, radius=1, on_enter=self.chest)

    async def on_start(self, session: SessionMetadata) -> None:
        self.searching.clear()
        self.keys.clear()

    @command("hunt", description="поиск сокровищ", cooldown=(1, 30))
    async def hunt(self, ctx: Context) -> None:
        uid = ctx.user.id
        if uid not in self.room:
            return
        self.searching.add(uid)
        if self.zones.inside("beacon", uid):
            await self.beacon(ctx.user)
        else:
            await self.api.whisper(uid, "Ключ ждёт у маяка. Подойди к нему!")

    async def beacon(self, user: User) -> None:
        if user.id in self.searching and user.id not in self.keys:
            self.keys.add(user.id)
            await self.api.whisper(user.id, "Ключ найден! Теперь подойди к сундуку.")

    async def chest(self, user: User) -> None:
        if user.id not in self.keys:
            return
        self.on_finish(user.id)
        today = datetime.now(UTC).date()
        earned = await self.progress.record(f"{today}:{user.id}", "treasure", [user], points=10)
        message = "Сундук открыт! Награда выдаётся раз в день (UTC)."
        if earned:
            message += " Достижение «Следопыт»!"
        await self.api.whisper(user.id, message)

    def on_finish(self, uid: str) -> None:
        self.searching.discard(uid)
        self.keys.discard(uid)

    async def on_user_leave(self, user: User) -> None:
        self.on_finish(user.id)


if __name__ == "__main__":
    TreasureBot().start()
