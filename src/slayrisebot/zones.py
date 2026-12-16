"""Круглые зоны на плоскости XZ по последним известным координатам."""

from __future__ import annotations

import math
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from .models import Location, Position, RoomUser, User


@dataclass(frozen=True, slots=True)
class _Zone:
    x: float
    z: float
    radius: float
    margin: float
    on_enter: Callable[[User], Awaitable[None]]
    on_exit: Callable[[User], Awaitable[None]] | None


class Zones:
    """Регистрируйте зоны в конструкторе бота до подключения. Движок не опрашивает сервер."""

    def __init__(self) -> None:
        self._zones: dict[str, _Zone] = {}
        self._active: dict[str, set[str]] = {}

    def __bool__(self) -> bool:
        return bool(self._zones)

    def add(
        self,
        name: str,
        *,
        x: float,
        z: float,
        radius: float,
        on_enter: Callable[[User], Awaitable[None]],
        on_exit: Callable[[User], Awaitable[None]] | None = None,
        margin: float = 0.15,
    ) -> None:
        """Выход происходит за внешней границей radius + margin, чтобы избежать дребезга."""
        if not name or name in self._zones:
            raise ValueError("Нужно уникальное имя зоны")
        if not all(map(math.isfinite, (x, z, radius, margin))) or radius <= 0 or margin < 0:
            raise ValueError("Проверьте координаты, радиус и отступ зоны")
        self._zones[name] = _Zone(x, z, radius, margin, on_enter, on_exit)

    def inside(self, name: str, user_id: str) -> bool:
        """Последнее известное положение игрока относительно зоны."""
        return name in self._active.get(user_id, ())

    def _seed(self, users: Iterable[RoomUser]) -> None:
        self._active.clear()
        if self._zones:
            for entry in users:
                self._update(entry.user.id, entry.location)

    def _update(self, user_id: str, location: Location | None) -> list[Callable[[User], Awaitable[None]]]:
        callbacks: list[Callable[[User], Awaitable[None]]] = []
        previous = self._active.get(user_id, set())
        current: set[str] = set()
        for name, zone in self._zones.items():
            was = name in previous
            if isinstance(location, Position):
                radius = zone.radius + (zone.margin if was else 0)
                if math.hypot(location.x - zone.x, location.z - zone.z) <= radius:
                    current.add(name)
                    if not was:
                        callbacks.append(zone.on_enter)
                    continue
            if was and zone.on_exit:
                callbacks.append(zone.on_exit)
        if current:
            self._active[user_id] = current
        else:
            self._active.pop(user_id, None)
        return callbacks
