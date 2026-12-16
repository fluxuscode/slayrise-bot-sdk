"""!quiz запускает личный диалог, другие игроки продолжают пользоваться ботом."""

from slayrisebot import Bot, Context, Dialog, command


class Quiz(Bot):
    @command("quiz", cooldown=(1, 30.0), description="ответить на вопрос")
    async def quiz(self, ctx: Context) -> None:
        if not self.sessions.dialog(ctx.user, self.ask):
            await ctx.api.whisper(ctx.user.id, "Диалог уже открыт или все места заняты.")

    async def ask(self, dialog: Dialog) -> None:
        uid = dialog.user.id
        await self.api.whisper(uid, "Сколько будет 6 x 7? Ответьте шёпотом.")
        for attempt in range(3):
            try:
                reply = await dialog.answer(timeout=30)
            except TimeoutError:
                await self.api.whisper(uid, "Время вышло. Начните заново с !quiz.")
                return
            if reply.strip() == "42":
                self.user_state(uid)["solved"] = True
                await self.api.whisper(uid, "Верно! Вам очко.")
                return
            if attempt < 2:
                await self.api.whisper(uid, "Не совсем. Попробуйте ещё раз.")
        await self.api.whisper(uid, "Попытки кончились. Напишите !quiz, чтобы начать заново.")


if __name__ == "__main__":
    Quiz().start()
