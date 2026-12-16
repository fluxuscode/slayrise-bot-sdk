"""Игровые сценарии без сети, реальных таймеров, пользовательских данных и Kvrocks."""

import asyncio
from collections import Counter

import pytest
from test_examples import load

from slayrisebot import (
    Bot,
    ChatEvent,
    CurrencyItem,
    EmoteEvent,
    Game,
    Harness,
    Position,
    Progress,
    Quest,
    User,
    UserMovedEvent,
)
from slayrisebot.engine import _Inbox


def test_independent_quizzes():
    async def scenario():
        bot = load("quiz").Quiz()
        h = Harness(bot)
        await h.start()
        alice = await h.join("alice")
        await h.join("bob")
        await h.say("alice", "!quiz")
        await h.say("bob", "!quiz")
        assert len(h.whispers) == 2
        await h.say("bob", "42")
        await h.say("eve", "42", whisper=True)
        assert not bot.user_state("user-bob")
        await h.say("bob", "42", whisper=True)
        assert bot.user_state("user-bob")["solved"]
        await h.leave(alice)
        await h.say("alice", "42", whisper=True)
        assert not bot.user_state(alice.id)
        await bot.sessions.close()
        assert not bot.sessions._jobs

    asyncio.run(scenario())


def test_slots_timeout_errors_and_reconnect():
    async def scenario():
        bot = Bot()
        h = Harness(bot)
        await h.start()
        u = await h.join("alice")
        bot.sessions.max_dialogs = 1
        cancelled = asyncio.Event()
        errors = []

        async def hold(_):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        async def fail(_):
            raise ValueError("fixture")

        async def report(error, event):
            errors.append(str(error))

        bot.on_error = report
        assert bot.sessions.dialog(u, hold, timeout=0.01)
        assert not bot.sessions.dialog(u, hold)
        assert not bot.sessions.dialog(User("b", "bob"), hold)
        await asyncio.wait_for(cancelled.wait(), 1)
        await asyncio.sleep(0)
        assert bot.sessions.dialog(u, fail)
        assert bot.sessions.play(Game("test"), hold)
        assert not bot.sessions.play(Game("busy"), hold)
        await asyncio.sleep(0)
        await h.start()
        assert errors == ["fixture"]
        assert not bot.sessions._jobs and bot.sessions.game is None
        assert not bot.sessions._dialogs

    asyncio.run(scenario())


def test_movement_flood_keeps_fifo_for_important_events():
    async def scenario():
        h = Harness(Bot())
        user = User("a", "alice")
        chat = ChatEvent(user, "!vote @bob", True)
        move = UserMovedEvent(user, Position(1, 0, 0))
        tip = h.event_tip(user, user, CurrencyItem("gold", 1))
        inbox = _Inbox(4)
        for item in (h.session, move, chat, tip):
            assert not inbox.put(item)
        for i in range(5000):
            assert inbox.put(UserMovedEvent(user, Position(i % 8, 0, 0)))
        assert [await inbox.get() for _ in range(3)] == [h.session, chat, tip]
        assert (await inbox.get()).position == Position(7, 0, 0)
        single = _Inbox(1)
        single.put(tip)
        assert single.put(move)
        assert await single.get() == tip

    asyncio.run(scenario())


def test_zones_no_polling_no_duplicate_entries():
    async def scenario():
        bot = Bot()
        h = Harness(bot)
        events = []

        async def enter(user):
            events.append(("enter", user.id))

        async def exit_zone(user):
            events.append(("exit", user.id))

        assert "user_moved" not in bot._subscriptions()
        bot.zones.add("stage", x=1, z=1, radius=1, on_enter=enter, on_exit=exit_zone)
        assert "user_moved" in bot._subscriptions()
        with pytest.raises(ValueError):
            bot.zones.add("stage", x=1, z=1, radius=1, on_enter=enter)
        await h.start()
        u = await h.join("a", Position(8, 0, 1))
        for i in range(10_000):
            await h.emit(UserMovedEvent(u, Position(2.05 if i % 2 else 1.95, 0, 1)))
        assert events == [("enter", u.id)]
        await h.emit(UserMovedEvent(u, Position(3, 0, 1)))
        await h.emit(UserMovedEvent(u, Position(1, 0, 1)))
        await h.leave(u)
        assert events == [("enter", u.id), ("exit", u.id)] * 2
        assert not bot.zones.inside("stage", u.id)
        assert [r.kind for r in h.requester.sent] == ["GetRoomUsersRequest"]

    asyncio.run(scenario())


def test_progress_idempotent_concurrent_restarts_and_ties(tmp_path):
    async def scenario():
        path = tmp_path / "test.sqlite3"
        quests = [Quest("winner", "win", 2, 20)]
        p = Progress(path, quests)
        u = User("a", "Ann")
        v = User("b", "Bob")
        await asyncio.gather(*(Progress(path, quests).record("1", "win", [u, v, v]) for _ in range(4)))
        assert await p.top() == [("Ann", 1), ("Bob", 1)]
        assert await p.record("2", "win", [u]) == {"a": ["winner"]}
        await p.record("3", "win", [User("a", "Ana")])
        assert await Progress(path, quests).profile("a") == (23, {"win": 3}, ["winner"])
        assert await p.top(1) == [("Ana", 23)]
        assert await p.profile("absent") == (0, {}, [])

    asyncio.run(scenario())


def test_fluxus_wave_and_follow_use_local_position(tmp_path):
    async def scenario():
        fluxus = load("fluxus_bot")
        bot = fluxus.FluxusBot(tmp_path / "profiles.json")
        h = Harness(bot)
        await h.start()
        u = User("a", "Ann")
        await h.emit(EmoteEvent(u, fluxus.WAVE, None))
        await h.emit(EmoteEvent(u, fluxus.WAVE, None))
        for i in range(100):
            point = Position(i, 0, 0)
            await h.emit(UserMovedEvent(u, point))
            assert await bot.where(u.id) == point
        assert len(h.requests("ReactionRequest")) == 1
        assert len(h.requests("GetRoomUsersRequest")) == 1

    asyncio.run(scenario())


def test_treasure_hunt_once_per_day(tmp_path):
    async def scenario():
        treasure = load("treasure")
        for _ in range(2):
            bot = treasure.TreasureBot(tmp_path / "treasure.sqlite3")
            h = Harness(bot)
            await h.start()
            user = await h.join("alice")
            await h.say("alice", "!hunt")
            for point in (Position(3, 0, 2), Position(8, 0, 6)):
                await h.emit(UserMovedEvent(user, point))
            assert await bot.progress.top() == [("alice", 10)]
            assert len(h.requests("GetRoomUsersRequest")) == 1

    asyncio.run(scenario())


@pytest.mark.parametrize("kind", ["fashion", "dance", "mafia"])
def test_party_games_end_to_end(kind, tmp_path):
    async def scenario():
        bot = load("party_games").PartyBot(tmp_path / "games.sqlite3")
        h = Harness(bot)
        await h.start()
        users = [await h.join(n) for n in ("ann", "bob", "dee", "eve")]
        done = asyncio.Event()
        phases = []
        night = []

        async def pause(seconds):
            game = bot.sessions.game
            phases.append(game.phase)
            if game.phase == "lobby":
                for u in users[1:]:
                    await h.say(u.username, "!join")
                await h.say("bob", "!join")
                await h.say("bob", "!mafia")
                assert len(game.players) == 4 and bot.sessions.game is game
            elif game.phase == "repeat":
                for _ in range(2):
                    await h.emit(EmoteEvent(users[0], bot.expected, None))
                await h.emit(EmoteEvent(users[1], "wrong", None))
                await h.emit(EmoteEvent(users[1], bot.expected, None))
                assert game.scores[users[0].id] == phases.count("repeat")
                assert not game.scores[users[1].id]
            elif game.phase == "vote":
                await h.say("bob", "!vote @ann")
                await h.say("outsider", "!vote @ann", whisper=True)
                await h.say("ann", "!vote @ann", whisper=True)
                assert not game.votes
                for u in users[1:]:
                    await h.say(u.username, "!vote @ann", whisper=True)
                    await h.say(u.username, "!vote @eve", whisper=True)
                assert set(game.votes.values()) == {users[0].id}
            elif game.phase == "night":
                mafia = game.players[bot.mafia_id]
                victim = next(u for u in users if u != mafia)
                await h.say(victim.username, "!vote @" + mafia.username, whisper=True)
                assert not game.votes
                await h.say(mafia.username, "!vote @" + victim.username, whisper=True)
                night.append(victim)
            elif game.phase == "day" and night:
                mafia = game.players[bot.mafia_id]
                for u in game.players.values():
                    if u != mafia:
                        await h.say(u.username, "!vote @" + mafia.username, whisper=True)
            await asyncio.sleep(0)

        bot.pause = pause
        await h.say("ann", "!" + kind)
        if bot.sessions.game:
            bot.sessions._jobs[None].add_done_callback(lambda _: done.set())
            await asyncio.wait_for(done.wait(), 2)
        assert bot.sessions.game is None
        assert "Победа!" in h.chats[-1]
        top = await bot.progress.top()
        if kind == "mafia":
            assert len(top) == 2 and night and night[0].username not in dict(top)
        else:
            assert top == [("ann", 15 if kind == "fashion" else 10)]
        counts = Counter(r.kind for r in h.requester.sent)
        assert counts["GetRoomUsersRequest"] == 1
        assert set(counts) <= {"GetRoomUsersRequest", "ChatRequest", "EmoteRequest"}
        print(kind, counts)

    asyncio.run(scenario())


def test_socket_disconnect_cancels_pending_dialogs():
    from aiohttp.test_utils import TestServer
    from fake_gateway import FakeGateway
    from test_connection import ALICE, TOKEN, wait_until

    async def scenario():
        gateway = FakeGateway()
        async with TestServer(gateway.app()) as server:
            bot = load("quiz").Quiz()
            task = asyncio.create_task(bot.run(token=TOKEN, room_id="room-9", url=str(server.make_url("/web/botapi"))))
            try:
                await wait_until(lambda: bot.session is not None)
                await gateway.push({"_type": "ChatEvent", "user": ALICE, "message": "!quiz", "whisper": False})
                await wait_until(lambda: "u1" in bot.sessions._dialogs)
                for ws in list(gateway.sockets):
                    await ws.close()
                await wait_until(lambda: gateway.connections == 2 and bot.connected and not bot.sessions._dialogs)
                await gateway.push({"_type": "ChatEvent", "user": ALICE, "message": "42", "whisper": True})
                bob = {"id": "u2", "username": "bob"}
                await gateway.push({"_type": "ChatEvent", "user": bob, "message": "!quiz", "whisper": False})
                await wait_until(lambda: "u2" in bot.sessions._dialogs)
                await gateway.push({"_type": "ChatEvent", "user": bob, "message": "42", "whisper": True})
                await wait_until(lambda: bot.user_state("u2").get("solved"))
                assert not bot.user_state("u1")
            finally:
                await bot.stop()
                await asyncio.wait_for(task, 5)
            assert not bot.sessions._jobs

    asyncio.run(scenario())


def test_leaving_a_match_invalidates_votes():
    game = Game("test", 3)
    for uid in "abc":
        assert game.join(User(uid, uid))
    assert not game.join(User("d", "d"))
    game.begin("vote")
    assert game.vote("a", "b") and game.vote("c", "a")
    assert len(game.leaders()) == 2
    game.leave("a")
    assert not game.votes
    assert not game.join(User("a", "a"))
