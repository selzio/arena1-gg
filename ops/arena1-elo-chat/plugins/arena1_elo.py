"""Read-only QLStats rating lookup for ARENA1. No balance, kicks, local/fallback rating."""
import re
import threading
import time
import requests
import minqlxtended

API = "https://qlstats.net/elo/"
MODES = frozenset(("duel", "ffa"))
SID = re.compile(r"7656[0-9]{13}\Z")
COLOR = re.compile(r"\^[0-9]")
SAFE = re.compile(r"[^\w .()\[\]@+!?'-]", flags=re.UNICODE)
MAX_BODY = 1024 * 1024
CACHE_TTL = 120.0
REQUEST_INTERVAL = 15.0


def clean_name(name):
    value = SAFE.sub("", COLOR.sub("", str(name))).strip()[:32]
    return value or "Player"


def rating_lookup(data, sid, mode):
    """Fail closed on missing/hidden/untracked/deactivated data. Never invent Elo."""
    if not isinstance(data, dict) or mode not in MODES:
        return None
    players = data.get("players")
    info = data.get("playerinfo")
    if not isinstance(players, list) or not isinstance(info, dict):
        return None
    person = info.get(sid)
    if not isinstance(person, dict) or person.get("privacy") != "public":
        return None
    if person.get("deactivated") is True or person.get("allowRating") is False:
        return None
    for row in players:
        if not isinstance(row, dict) or str(row.get("steamid")) != sid:
            continue
        value = row.get(mode)
        if not isinstance(value, dict):
            return None
        elo, games = value.get("elo"), value.get("games")
        if type(elo) is not int or type(games) is not int or not (0 < elo < 10000 and games > 0):
            return None
        return (elo, games)
    return None


def query_ratings(ids, mode):
    import json
    ids = tuple(dict.fromkeys(str(x) for x in ids))
    if not ids or len(ids) > 16 or not all(SID.fullmatch(x) for x in ids) or mode not in MODES:
        raise ValueError("invalid rating request")
    # Explicitly do not follow redirects, or send IDs anywhere but HTTPS QLStats.
    with requests.get(API + "+".join(ids), timeout=(3, 5), allow_redirects=False,
                      stream=True, headers={"Accept": "application/json", "User-Agent": "ARENA1-Elo/1.0"}) as response:
        if response.status_code != 200:
            raise ValueError("rating service unavailable")
        body = bytearray()
        for part in response.iter_content(16384):
            body.extend(part)
            if len(body) > MAX_BODY:
                raise ValueError("rating response oversized")
        data = json.loads(body)
    if not isinstance(data, dict) or not isinstance(data.get("players"), list) or not isinstance(data.get("playerinfo"), dict):
        raise ValueError("invalid rating response")
    return {sid: rating_lookup(data, sid, mode) for sid in ids}


class arena1_elo(minqlxtended.Plugin):
    def __init__(self):
        self._next_request = {}
        self._cache = {}
        self._busy = False
        self.add_command("elo", self.cmd_elo, permission=0, usage="[connected player name or slot]")
        self.add_command(("ratings", "elos"), self.cmd_ratings, permission=0)
        minqlxtended.get_logger(self).info("ARENA1 ELO chat commands loaded: !elo, !ratings, !elos (read-only QLStats)")

    def _mode(self):
        game = self.game
        return game.type_short.lower() if game and game.type_short.lower() in MODES else None

    @staticmethod
    def _sid(player):
        try:
            value = str(player.steam_id)
            return value if SID.fullmatch(value) else None
        except (ValueError, AttributeError, RuntimeError):
            return None

    def _snapshot(self, player):
        sid = self._sid(player)
        if sid is None:
            return None
        return (int(player.id), sid, clean_name(player.name))

    def cmd_elo(self, player, msg, channel):
        if len(msg) == 1:
            target = self._snapshot(player)
        else:
            arg = clean_name(" ".join(msg[1:])).casefold()
            candidates = [p for candidate in self.players() if (p := self._snapshot(candidate)) is not None]
            if arg.isdecimal():
                exact = [p for p in candidates if p[0] == int(arg)]
            else:
                exact = [p for p in candidates if p[2].casefold() == arg]
                if not exact:
                    exact = [p for p in candidates if arg in p[2].casefold()]
            target = exact[0] if len(exact) == 1 else None
            if target is None:
                player.tell("QLStats: player not found or ambiguous. Use a connected player's exact name or slot.")
                return
        self._request(player, [target] if target else [])

    def cmd_ratings(self, player, msg, channel):
        if len(msg) > 1:
            player.tell("Use !ratings to list connected players' current-mode public ratings.")
            return
        targets = [p for candidate in self.players() if (p := self._snapshot(candidate)) is not None]
        self._request(player, targets[:16])

    def _request(self, player, targets):
        requester = self._snapshot(player)
        mode = self._mode()
        if mode is None or requester is None or not targets:
            player.tell("QLStats: no valid connected human player or supported game mode.")
            return
        now = time.monotonic()
        self._next_request = {sid: t for sid, t in self._next_request.items() if t > now}
        self._cache = {key: val for key, val in self._cache.items() if val[0] > now}
        if requester[1] in self._next_request:
            player.tell("QLStats: please wait 15 seconds between rating requests.")
            return
        if self._busy:
            player.tell("QLStats: another lookup is running; try again shortly.")
            return
        self._next_request[requester[1]] = now + REQUEST_INTERVAL
        cached = {t[1]: self._cache[(mode, t[1])][1] for t in targets if (mode, t[1]) in self._cache}
        todo = tuple(t[1] for t in targets if t[1] not in cached)
        if not todo:
            self._deliver(requester, mode, targets, cached, True)
            return
        self._busy = True
        threading.Thread(target=self._worker, args=(requester, mode, tuple(targets), cached, todo),
                         daemon=True, name="arena1-qlstats").start()

    def _worker(self, requester, mode, targets, cached, todo):
        # Never touch game state from this worker. No player names or IDs logged.
        try:
            fetched = query_ratings(todo, mode)
            result = dict(cached)
            result.update(fetched)
            success = True
        except Exception:
            fetched, result, success = {}, {}, False
        self._finish(requester, mode, targets, result, fetched, success)

    @minqlxtended.next_frame
    def _finish(self, requester, mode, targets, result, fetched, success):
        if not self.is_loaded:
            return
        self._busy = False
        now = time.monotonic()
        for sid, value in fetched.items():
            self._cache[(mode, sid)] = (now + CACHE_TTL, value)
        self._deliver(requester, mode, targets, result, success)

    def _deliver(self, requester, mode, targets, result, success):
        # Recheck slot identity and current mode on the game-thread; don't message re-used slots.
        try:
            player = self.player(requester[0])
            if player is None or self._sid(player) != requester[1] or self._mode() != mode:
                return
            if not success:
                player.tell("QLStats: rating service unavailable. Please try again later.")
                return
            player.tell("QLStats " + mode.upper() + " (public ratings):")
            for _, sid, name in targets:
                value = result.get(sid)
                if value is None:
                    player.tell(name + ": no public rating")
                else:
                    player.tell(f"{name}: {value[0]} ELO ({value[1]} games)")
        except (ValueError, AttributeError, RuntimeError):
            return
