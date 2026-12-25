"""Typed control requests for the dedicated ARENA1 FFA server (local Unix socket)."""
import asyncio
import json
import re
import time
from pathlib import Path

from public_stage import stage_map

MAX_FRAME = 16_384
OPERATIONS = frozenset({"prepare", "status", "arm", "result", "close", "access", "finish"})
PHASES = frozenset({"warming", "armed", "running", "finished", "review", "locked"})
MAPS = {"almostlost": "almostlost", "campgrounds": "campgrounds", "asylum": "asylum", "bloodrun": "bloodrun"}
MATCH = re.compile(r"(?:[A-D]|FINAL)")
STEAM = re.compile(r"[0-9]{17}")
PASSWORD = re.compile(r"[A-Za-z0-9_-]{24,50}")
GUID = re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
PUBLIC_ERRORS = {
    "not-bound": "Этот матч ещё не подготовлен на игровом сервере.",
    "busy": "Игровой сервер уже занят или на нём есть игроки.",
    "not-ready": "Сервер не подтвердил полный состав матча по SteamID. Не нажимайте Ready до сверки.",
    "no-result": "Сервер ещё не подтвердил завершённый результат.",
    "review": "Состав, счёт, ничья или состояние сервера требуют ручной проверки.",
    "server-unverified": "Не удалось подтвердить настройки защищённого сервера ARENA1 FFA.",
    "bad-request": "Запрос не совпадает с опубликованным этапом и назначенным матчем.",
}


class GameControlError(Exception):
    def __init__(self, code):
        super().__init__(PUBLIC_ERRORS.get(code, "Игровой сервер управления недоступен. Изменения не подтверждены."))
        self.code = code


def active_binding(state, channel_id, match, *, now=None, op="status"):
    if op not in OPERATIONS:
        raise GameControlError("bad-request")
    now = time.time() if now is None else now
    roster = state.get("groups", {}).get(match, [])
    message_id = state.get("announcement_message")
    map_key = stage_map(state)
    launch = state.get("schedule", {}).get(match)
    if (not MATCH.fullmatch(match) or state.get("announcement_channel") != channel_id
            or type(message_id) is not int or message_id <= 0
            or (op not in {"status", "close", "finish"} and (state.get("phase") not in ("groups", "final")
                or (match == "FINAL") != (state.get("phase") == "final") or match in state.get("results", {})))
            or state.get("phase") not in ("groups", "final", "done") or map_key not in MAPS
            or type(launch) is not int or not 2 <= len(roster) <= 8):
        raise GameControlError("bad-request")
    # Server preparation starts in the published warmup slot. An organizer must
    # reschedule stale matches explicitly instead of repurposing an old stage.
    warmup = state.get("join_schedule", {}).get(match, launch - 600)
    if type(warmup) is not int or (op in {"prepare", "arm"} and not warmup <= now <= launch + 300):
        raise GameControlError("bad-request")
    try:
        steam = [state["players"][uid]["steam"] for uid in roster]
    except (KeyError, TypeError):
        raise GameControlError("bad-request") from None
    if not all(isinstance(s, str) and STEAM.fullmatch(s) for s in steam) or len(steam) != len(set(steam)):
        raise GameControlError("bad-request")
    spectators = []
    for uid in state.get("observers", {}).get(match, []):
        sid = state.get("players", {}).get(uid, {}).get("steam")
        if isinstance(sid, str) and STEAM.fullmatch(sid) and sid not in steam:
            spectators.append(sid)
    return dict(v=1, op=op, channel=channel_id, message=message_id,
                match=match, map=MAPS[map_key], steam=steam, spectators=spectators)


class UnixGameControl:
    def __init__(self, socket_path, game_address):
        self.path = Path(socket_path)
        m = re.fullmatch(r"[a-zA-Z0-9.-]+:([0-9]{1,5})", game_address)
        if not self.path.is_absolute() or not m or not 1 <= int(m[1]) <= 65535:
            raise ValueError("Invalid ARENA1 control configuration")
        self.address = game_address

    async def request(self, binding):
        try:
            return await asyncio.wait_for(self._request(binding), timeout=12)
        except GameControlError:
            raise
        except (OSError, TimeoutError, UnicodeError, ValueError):
            raise GameControlError("unavailable") from None

    async def _request(self, binding):
        reader, writer = await asyncio.open_unix_connection(str(self.path), limit=MAX_FRAME)
        try:
            writer.write(json.dumps(binding, separators=(",", ":")).encode() + b"\n")
            await writer.drain()
            line = await reader.readline()
            response = json.loads(line)
        finally:
            writer.close()
        if not isinstance(response, dict):
            raise GameControlError("server-unverified")
        if response.get("ok") is not True:
            error = response.get("error")
            raise GameControlError(error if isinstance(error, str) else "unavailable")
        if (response.get("v") != 1 or any(response.get(k) != binding[k] for k in ("channel", "message", "match"))
                or response.get("phase") not in PHASES or response.get("map") != binding["map"]):
            raise GameControlError("server-unverified")
        if binding["op"] in {"prepare", "access"} and not PASSWORD.fullmatch(str(response.get("password", ""))):
            raise GameControlError("server-unverified")
        if binding["op"] == "result":
            rows = response.get("rows")
            if (not isinstance(rows, list) or any(not isinstance(r, dict) or not STEAM.fullmatch(str(r.get("steam", "")))
                      or type(r.get("score")) is not int for r in rows)
                    or not GUID.fullmatch(str(response.get("guid", ""))) or response["phase"] != "finished"
                    or set(r["steam"] for r in rows) != set(binding["steam"]) or len(rows) != len(binding["steam"])
                    or len({r["score"] for r in rows}) != len(rows)):
                raise GameControlError("review")
        return response
