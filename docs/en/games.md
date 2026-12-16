**English** | [Русский](../ru/games.md) | [Português (Brasil)](../pt-BR/games.md)

# Games and dialogs

## Hosting a game

Install the SDK as in the [quick start](quickstart.md). Each example runs as a separate bot. Start one process per bot with its usual token and room ID. Players can use their existing client.

```bash
python examples/party_games.py
```

- Open registration with `!fashion`, `!dance` or `!mafia`. The host joins automatically. Others have 20 seconds to send `!join`. The room owner can use `!stopgame`.
- Fashion Show gives 2–8 players 90 seconds to dress. Each gets eight seconds on stage. Whisper `!vote @name` to the bot within 20 seconds. At least two valid votes and a single leader are required. No outfit requests are sent.
- Dance Battle gives 2–8 players three rounds of ten seconds. Repeat the gesture. Only the first emote per player counts. Tied leaders with at least one correct move share the win.
- Mafia needs 4–8 players. Roles arrive by whisper. During the day, whisper a vote within 30 seconds. At night only the mafia votes, within 15 seconds. The town wins by eliminating the mafia. The mafia wins by reaching the last pair through a vote. Departures remove votes. A stalled game ends without a reward.
- Check `!quests` or `!top`. These points belong to the bot. They have no effect on a player's game wallet.

## Building your own

`bot.sessions.dialog(user, handler)` starts an independent task like the one in `examples/quiz.py`. Use `await dialog.answer(timeout=30)` for that player's next non-command whisper. The inbox accepts four pending replies. One dialog per user, up to 64 by default. Exit cancels the dialog. `bot.sessions.play(game, handler)` reserves one room game. Both return `False` if busy. Their default deadlines are 120 and 600 seconds. Reconnecting cancels active scenarios.

`Game.join` admits players in the lobby. `Game.begin` changes phase and clears votes. `Game.vote` rejects duplicate, self and outsider votes. `Game.leaders` returns all leaders. Your bot controls voting phases, eligibility and rewards.

Register `bot.zones.add` before connecting as in `examples/treasure.py`. Set the beacon and chest coordinates for your room and send `!hunt`. Zones use XZ targets, including in 3D. A target is not proof of arrival. Seats and departures clear membership. The initial snapshot does not fire callbacks. Movement subscriptions are enabled automatically. Use a short callback and avoid polling.

`Progress` stores quests and rankings in a local SQLite file. Use a separate persistent file per room and bot. Call `record` once for a group with a unique event ID. A retry with that ID is ignored. Quest names must be stable. `profile` returns points, counters and achievements. `top` lists leaders. Back up the file. The event ledger grows with completed awards.
