"""Persistent single-event state machine. All mutations are transactional."""
import json, math, random, re, secrets, sqlite3, subprocess, time
from contextlib import closing, contextmanager
from pathlib import Path
from public_stage import MAP_CATALOG
from checkin_timing import CHECKIN_LEAD_SECONDS, morning_checkin_window, checkin_lead

RULES = "FFA · 8 игроков + 8 наблюдателей · Ready всех игроков · 55 фрагов или 15 минут"
_KEEP_MAP = object()
DRAW = Path(__file__).with_name("draw.cjs")
MATCH_WARMUP_SECONDS = 10 * 60
MATCH_GAME_SECONDS = 15 * 60
MATCH_SLOT_SECONDS = MATCH_WARMUP_SECONDS + MATCH_GAME_SECONDS

def registration_open(state):
    phase=state.get("phase")
    deadline=state.get("checkin_until")
    return (phase=="registration" and (not state.get("autonomous") or not state.get("event_starts") or time.time()<state["event_starts"])) or (phase=="checkin" and type(deadline) is int and time.time()<deadline)

STAGES = ("registration", "checkin", "groups", "final", "done", "cancelled")

class RuleError(ValueError):
    pass

def require(ok, message):
    if not ok:
        raise RuleError(message)

def automatic_final_quotas(sizes, seed):
    count=len(sizes)
    if count<2:
        return []
    slots, extras=divmod(8,count)
    quotas=[slots]*count
    # Extra places go to bigger groups. Equal sizes are broken by the same saved draw code.
    order=list(range(count))
    random.Random("arena1-final-quotas:"+seed).shuffle(order)
    order.sort(key=lambda i:sizes[i],reverse=True)
    for i in order[:extras]:
        quotas[i]+=1
    return quotas


def set_match_slot(state, match, join):
    state.setdefault("join_schedule",{})[match]=join
    state["schedule"][match]=join+MATCH_WARMUP_SECONDS

def steam_id(value):
    value = value.strip()
    m = re.fullmatch(r"(?:https://steamcommunity\.com/profiles/)?(7656[0-9]{13})/?", value)
    require(m, "Нужен SteamID64 или ссылка steamcommunity.com/profiles/…")
    n = int(m[1])
    require(76561197960265728 < n <= 76561202255233023, "Недействительный индивидуальный SteamID64.")
    return m[1]

def utc_text(value):
    from datetime import datetime, timezone
    try:
        return int(datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        raise RuleError("Укажи UTC: YYYY-MM-DD HH:MM.") from None

def player_nickname(value):
    name = " ".join(value.split())
    require(1 <= len(name) <= 32, "Ник должен содержать от 1 до 32 знаков.")
    return name


def announcement_fields(title_en, description_en):
    title_en, description_en=(title_en or "").strip(),(description_en or "").strip()
    require(bool(title_en)==bool(description_en) and len(title_en)<=80 and len(description_en)<=500,
            "Для EN укажи оба поля: название до 80 и описание до 500 знаков.")
    return dict(title_en=title_en,description_en=description_en)


class Tournament:
    def __init__(self, filename, profiles=None):
        self.filename = filename
        self.profiles = str(profiles or Path(filename).with_name("profiles.sqlite3"))
        require(Path(self.profiles).resolve()!=Path(filename).resolve(),"База профилей и база турнира должны быть отдельными файлами.")
        with closing(sqlite3.connect(self.profiles, timeout=5)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS player_profiles (discord_id TEXT PRIMARY KEY, nickname TEXT NOT NULL)")
            columns={row[1] for row in db.execute("PRAGMA table_info(player_profiles)")}
            for name,kind in (("steam_id","TEXT"),("steam_nickname","TEXT"),("steam_checked","INTEGER NOT NULL DEFAULT 0")):
                if name not in columns:
                    db.execute(f"ALTER TABLE player_profiles ADD COLUMN {name} {kind}")
        with closing(sqlite3.connect(filename)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS tournament (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS tournament_archive (id INTEGER PRIMARY KEY AUTOINCREMENT, archived_at INTEGER NOT NULL, data TEXT NOT NULL)")
        existing=self.read().get("players",{})
        if existing:
            with closing(sqlite3.connect(self.profiles,timeout=5)) as db, db:
                for uid,p in existing.items():
                    db.execute("""INSERT INTO player_profiles (discord_id,nickname,steam_id) VALUES(?,?,?)
                                  ON CONFLICT(discord_id) DO UPDATE SET steam_id=COALESCE(player_profiles.steam_id,excluded.steam_id)""",
                               (uid,p["name"],p["steam"]))

    def attach_profiles(self,db):
        db.execute("ATTACH DATABASE ? AS profiles",(self.profiles,))

    @contextmanager
    def transaction(self, with_profiles=False):
        with closing(sqlite3.connect(self.filename, timeout=5)) as db, db:
            if with_profiles:
                self.attach_profiles(db)
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT data FROM tournament WHERE id=1").fetchone()
            state = json.loads(row[0]) if row else {}
            yield (state,db) if with_profiles else state
            if state:
                db.execute("INSERT INTO tournament VALUES(1,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (json.dumps(state, ensure_ascii=False),))

    def read(self):
        with closing(sqlite3.connect(self.filename)) as db:
            row = db.execute("SELECT data FROM tournament WHERE id=1").fetchone()
        return self.with_profile_names(json.loads(row[0]) if row else {})

    def with_profile_names(self,state):
        players=state.get("players",{})
        if players:
            params=",".join("?" for _ in players)
            # Profiles supply display names only; old results still store the exact original IDs and places.
            with closing(sqlite3.connect(self.profiles,timeout=5)) as db:
                for uid,name in db.execute(f"SELECT discord_id,nickname FROM player_profiles WHERE discord_id IN ({params})",tuple(players)):
                    players[uid]["name"]=name
        return state

    def cancel(self,expected_title):
        with self.transaction() as s:
            require(s.get("title")==expected_title and s.get("phase") in ("registration","checkin","groups","final"),
                    "Активный этап уже изменился или завершён.")
            s["phase"]="cancelled"
            s["cancelled_at"]=int(time.time())

    def archive_current(self,expected):
        with closing(sqlite3.connect(self.filename,timeout=5)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT data FROM tournament WHERE id=1").fetchone()
            require(row,"Нет этапа для архивации.")
            state=json.loads(row[0])
            require(state.get("phase") in ("done","cancelled"),"Сначала заверши или отмени этап.")
            require(all(state.get(k)==expected.get(k) for k in ("title","announcement_message","event_starts","phase")),
                    "Этап изменился. Сверь название и повтори команду.")
            number=db.execute("INSERT INTO tournament_archive(archived_at,data) VALUES(?,?)",(int(time.time()),row[0])).lastrowid
            db.execute("DELETE FROM tournament WHERE id=1")
            return number

    def archives(self):
        with closing(sqlite3.connect(self.filename,timeout=5)) as db:
            rows=db.execute("""SELECT id,archived_at,json_extract(data,'$.title'),json_extract(data,'$.phase')
                               FROM tournament_archive ORDER BY id DESC LIMIT 40""").fetchall()
        return rows

    def archive_states(self):
        with closing(sqlite3.connect(self.filename,timeout=5)) as db:
            rows=db.execute('SELECT data FROM tournament_archive ORDER BY id DESC').fetchall()
        return [self.with_profile_names(json.loads(row[0])) for row in rows]

    def archive_by_number(self,number):
        with closing(sqlite3.connect(self.filename,timeout=5)) as db:
            row=db.execute("SELECT data FROM tournament_archive WHERE id=?",(number,)).fetchone()
        require(row,"Этап с таким номером не найден в архиве этого канала.")
        return self.with_profile_names(json.loads(row[0]))

    def create(self, title, cap=32):
        require(2 <= cap <= 32 and 1 <= len(title.strip()) <= 80, "Допустимо 2–32 игрока и название до 80 знаков.")
        with self.transaction() as s:
            require(not s, "Турнир уже создан. Для следующего события нужен новый файл базы.")
            s.update(title=title.strip(), cap=cap, phase="registration", players={}, groups={}, observers={}, schedule={}, results={}, checkin_until=None)

    def prepare_announcement(self, title, starts, description, channel, *, title_en="", description_en="", map_name=None):
        extra=announcement_fields(title_en,description_en)
        require(len((description or "").strip())+len(extra["description_en"])<=1000,
                "Два описания вместе должны быть не длиннее 1000 знаков.")
        require(map_name is None or map_name in MAP_CATALOG,"Карта не поддерживается в анонсах.")
        title, description = title.strip(), description.strip()
        require(1 <= len(title) <= 80 and 1 <= len(description) <= 800,
                "Укажи название до 80 знаков и описание до 800 знаков.")
        require(starts > time.time(), "Дата турнира должна быть в будущем.")
        with self.transaction() as s:
            require(not s or s.get("phase")=="registration", "Анонс регистрации можно настроить только до check-in.")
            require(not s.get("announcement_message"), "Анонс уже опубликован. Второй пост не создан.")
            require(not s.get("announcement_channel") or s["announcement_channel"]==channel,
                    "Заверши публикацию в том же канале, где её начал.")
            if not s:
                s.update(cap=32, phase="registration", players={}, groups={}, observers={},
                         schedule={}, results={}, checkin_until=None)
            s.setdefault('public_slug',secrets.token_hex(8))
            s.update(title=title,event_starts=starts,description=description,announcement_channel=channel,**extra)
            s["map"]=map_name
            return dict(s)

    def edit_announcement(self,expected_message,title,starts,description,*,title_en=None,description_en=None,map_name=_KEEP_MAP):
        require(map_name is _KEEP_MAP or map_name is None or map_name in MAP_CATALOG,
                "Карта не поддерживается в анонсах.")
        extra=announcement_fields(title_en,description_en) if title_en is not None or description_en is not None else {}
        title,description=title.strip(),description.strip()
        require(1 <= len(title) <= 80 and 1 <= len(description) <= 800,
                "Укажи название до 80 знаков и описание до 800 знаков.")
        with self.transaction() as s:
            require(s.get("announcement_message")==expected_message and expected_message,
                    "Анонс уже изменился. Открой панель заново.")
            require(s.get("phase") in ("registration","checkin"),"Анонс редактируется до жеребьёвки.")
            now=time.time()
            require(starts>now,"Дата турнира должна быть в будущем.")
            deadline=s.get("checkin_until")
            if s.get("phase")=="checkin" and s.get("automatic_checkin") and deadline and now<deadline:
                deadline=starts-checkin_lead(s)
                require(deadline>now,"До начала должно оставаться больше часа.")
                s["checkin_until"]=deadline
            require(not deadline or starts>=deadline,
                    "Начало не может быть раньше дедлайна check-in.")
            require(len(description)+len(extra.get("description_en",s.get("description_en","")))<=1000,
                    "Два описания вместе должны быть не длиннее 1000 знаков.")
            s.update(title=title,event_starts=starts,description=description,**extra)
            if map_name is not _KEEP_MAP:
                s["map"]=map_name

    def save_announcement(self, channel, message):
        with self.transaction() as s:
            require(s.get("announcement_channel")==channel and not s.get("announcement_message"),
                    "Канал анонса не совпадает или пост уже сохранён.")
            s["announcement_message"]=message

    def register(self, uid, nick, steam, fallback_name="",steam_nickname=None):
        steam = steam_id(steam)
        with self.transaction(with_profiles=True) as (s,db):
            require(registration_open(s), "Регистрация закрыта.")
            old = s["players"].get(uid)
            require(old or len(s["players"]) < 256, "Очередь заполнена. Обратись к организатору.")
            require(not any(p["steam"] == steam and k != uid for k,p in s["players"].items()), "На этот SteamID уже есть заявка.")
            saved=db.execute("SELECT nickname,steam_id FROM profiles.player_profiles WHERE discord_id=?",(uid,)).fetchone()
            bound=(saved[1] if saved else None) or (old["steam"] if old else None)
            require(not bound or bound==steam,"К этому Discord-профилю уже привязан другой Steam-аккаунт. Используй привязанный Steam.")
            candidate=(steam_nickname or "").strip()[:32] or nick.strip() or (saved[0] if saved else "") or (old["name"] if old else "") or fallback_name[:32]
            require(candidate,"Steam не отдал имя. Укажи игровой ник вручную.")
            name=player_nickname(candidate)
            db.execute("""INSERT INTO profiles.player_profiles (discord_id,nickname,steam_id,steam_nickname,steam_checked) VALUES(?,?,?,?,?)
                          ON CONFLICT(discord_id) DO UPDATE SET nickname=excluded.nickname,steam_id=COALESCE(player_profiles.steam_id,excluded.steam_id),
                          steam_nickname=CASE WHEN player_profiles.steam_id=excluded.steam_id THEN COALESCE(excluded.steam_nickname,player_profiles.steam_nickname) ELSE excluded.steam_nickname END,
                          steam_checked=excluded.steam_checked""",(uid,name,steam,name if steam_nickname else None,int(time.time())))
            s["players"][uid] = dict(name=name, steam=steam, checked=bool(old and old["steam"]==steam and old["checked"]),
                                     priority=old["priority"] if old else max((p["priority"] for p in s["players"].values()),default=0)+1)
            return name

    def update_nickname(self,uid,nick):
        name=player_nickname(nick)
        with self.transaction(with_profiles=True) as (s,db):
            old=s.get("players",{}).get(uid)
            saved=db.execute("SELECT 1 FROM profiles.player_profiles WHERE discord_id=?",(uid,)).fetchone()
            require(old or saved,"Профиль появится после первой заявки.")
            db.execute("""INSERT INTO profiles.player_profiles (discord_id,nickname,steam_id) VALUES(?,?,?)
                          ON CONFLICT(discord_id) DO UPDATE SET nickname=excluded.nickname""",(uid,name,old["steam"] if old else None))
            if old:
                old["name"]=name
        return name

    def player_profile(self,uid):
        with closing(sqlite3.connect(self.profiles,timeout=5)) as db:
            row=db.execute("SELECT nickname,steam_id FROM player_profiles WHERE discord_id=?",(uid,)).fetchone()
        return row or ("","")

    def profiles_due(self,since,limit=16):
        with closing(sqlite3.connect(self.profiles,timeout=5)) as db:
            return db.execute("""SELECT discord_id,steam_id FROM player_profiles
                                 WHERE steam_id IS NOT NULL AND steam_checked<=?
                                 ORDER BY steam_checked,discord_id LIMIT ?""",(since,limit)).fetchall()

    def sync_steam_nickname(self,uid,connected_steam_id,name):
        candidate=" ".join((name or "").split())[:32].strip() or None
        with closing(sqlite3.connect(self.profiles,timeout=5)) as db, db:
            db.execute("""UPDATE player_profiles
                          SET nickname=CASE WHEN ? IS NOT NULL AND (steam_nickname IS NULL OR steam_nickname<>?) THEN ? ELSE nickname END,
                              steam_nickname=COALESCE(?,steam_nickname),steam_checked=?
                          WHERE discord_id=? AND steam_id=?""",
                       (candidate,candidate,candidate,candidate,int(time.time()),uid,connected_steam_id))

    def withdraw(self, uid):
        with self.transaction() as s:
            require(s.get("phase") in ("registration","checkin"), "После жеребьёвки сообщи об отказе организатору.")
            require(uid in s["players"], "Активной заявки нет.")
            del s["players"][uid]

    def enable_autonomous(self, message):
        """Opt in only for the configured public stage. Preserve all registrations."""
        with self.transaction() as s:
            if not message or s.get("announcement_message")!=message:
                return False
            if s.get("autonomous"):
                return True
            if s.get("phase") not in ("registration","checkin"):
                return False
            s["autonomous"]=True
            if s.get("phase")=="checkin" and type(s.get("event_starts")) is int:
                s["checkin_until"]=s["event_starts"]
            return True

    def auto_set(self, message, **fields):
        with self.transaction() as s:
            require(s.get("announcement_message")==message and s.get("autonomous"),"Этап изменился.")
            s.setdefault("automation",{}).update(fields)

    def auto_claim(self, message, key):
        with self.transaction() as s:
            if s.get("announcement_message")!=message or not s.get("autonomous"):
                return False
            claims=s.setdefault("automation",{}).setdefault("posts",[])
            if key in claims:
                return False
            claims.append(key)
            return True

    def auto_reschedule(self, message, match, now):
        """Future slots follow the real previous match; never change a scored slot."""
        with self.transaction() as s:
            require(s.get("autonomous") and s.get("announcement_message")==message,"Этап изменился.")
            pending=[k for k in s.get("groups",{}) if k not in s.get("results",{})]
            pending.sort(key=lambda k:s["join_schedule"][k])
            require(pending and pending[0]==match,"Не следующий матч.")
            join=s["join_schedule"][match]
            if now>join+30:
                shift=now-join
                for k in pending:
                    set_match_slot(s,k,s["join_schedule"][k]+shift)
                return True
            return False

    def open_checkin(self, deadline=None):
        automatic=deadline is None
        with self.transaction() as s:
            require(s.get("phase") == "registration", "Check-in можно открыть только после регистрации.")
            starts=s.get("event_starts")
            if automatic:
                require(type(starts) is int, "Сначала укажи дату и время старта в анонсе этапа.")
                deadline=starts-checkin_lead(s)
            now=time.time()
            require(deadline > now, "До начала должно оставаться больше часа." if automatic
                    else "Окончание check-in должно быть в будущем.")
            require(not starts or deadline <= starts, "Закрой check-in не позже начала турнира.")
            s.update(phase="checkin",checkin_opens=int(now),checkin_until=deadline,automatic_checkin=automatic)
            return deadline

    def open_morning_checkin(self, channel):
        """Open only a published registration in its original public channel."""
        state=self.read()
        if (state.get("phase")!="registration" or state.get("announcement_channel")!=channel
                or not state.get("announcement_message") or not morning_checkin_window(state.get("event_starts"),time.time(),checkin_lead(state))):
            return False
        with self.transaction() as s:
            starts=s.get("event_starts")
            now=time.time()
            if (s.get("phase")!="registration" or s.get("announcement_channel")!=channel
                    or not s.get("announcement_message") or not morning_checkin_window(starts,now,checkin_lead(s))):
                return False
            s.update(phase="checkin",checkin_opens=int(now),checkin_until=starts-checkin_lead(s),
                     automatic_checkin=True,morning_checkin=True)
            return True

    def claim_morning_checkin_notice(self, channel, message):
        """Claim before sending: ambiguous Discord responses must not create duplicates."""
        with self.transaction() as s:
            now=time.time()
            if (s.get("phase")!="checkin" or not s.get("morning_checkin") or s.get("morning_notice_claimed")
                    or (s.get("announcement_channel"),s.get("announcement_message"))!=(channel,message)
                    or not morning_checkin_window(s.get("event_starts"),now,checkin_lead(s)) or not now<s["checkin_until"]):
                return None
            s["morning_notice_claimed"]=int(now)
            return s["checkin_until"]

    def checkin(self, uid):
        with self.transaction() as s:
            require(s.get("phase") == "checkin" and time.time() < s["checkin_until"], "Check-in сейчас закрыт.")
            require(uid in s["players"], "Для check-in нужна заявка.")
            s["players"][uid]["checked"] = True

    def draw(self, seed=None, quotas=None, ratings=None):
        seed=secrets.token_hex(6) if seed is None else seed.strip()
        require(1 <= len(seed) <= 64, "Код жеребьёвки: 1–64 символа.")
        with self.transaction() as s:
            require(s.get("phase") == "checkin" and time.time() >= s["checkin_until"], "Дождись конца check-in.")
            entrants = sorted((uid for uid, p in s["players"].items() if p["checked"]),key=lambda uid:s["players"][uid]["priority"])
            starters, reserve = entrants[:s["cap"]], entrants[s["cap"]:]
            n=len(starters); require(n >= 2,"Нужно хотя бы два игрока с check-in.")
            count=math.ceil(n/8)
            if count == 4 and n == 32:
                require(quotas in (None,[],[2,2,2,2]),"При 32 участниках проходят по двое; формат зафиксирован.")
                quotas=[2]*4
            elif count == 1:
                require(not quotas,"При 2–8 игроках один финальный матч: квоты не нужны.")
            elif quotas is not None:
                require(len(quotas) == count and all(q >= 2 for q in quotas) and sum(quotas)==8,
                        f"Для {count} групп укажи квоты до матчей: по 2+ из каждой, всего 8.")
            if count > 1:
                rows = [dict(uid=uid,name=s["players"][uid]["name"],rating=(ratings or {}).get(s["players"][uid]["steam"])) for uid in starters]
                cmd=subprocess.run(["node",str(DRAW)],input=json.dumps(dict(rows=rows, seed=seed)),
                                   capture_output=True,text=True,timeout=5,check=True)
                groups=json.loads(cmd.stdout)
                if quotas is None:
                    quotas=automatic_final_quotas([len(g["players"]) for g in groups],seed)
                require(all(q<=len(g["players"]) for q,g in zip(quotas,groups)),"Квота больше состава группы.")
                s["groups"]={g["name"]:[p["uid"] for p in g["players"]] for g in groups}
            else:
                s["groups"]={"FINAL":starters}
            announced_start=s.get("event_starts")
            if type(announced_start) is int and announced_start>0:
                s["automatic_schedule"]=True
                for index,match in enumerate(sorted(s["groups"])):
                    if match not in s["schedule"]:
                        set_match_slot(s,match,announced_start+index*MATCH_SLOT_SECONDS)
            s.update(seed=seed,quotas=dict(zip(s["groups"],quotas or [])),reserve=reserve,ratings=ratings or {},initial_groups=dict(s["groups"]),substitutions=[],phase="groups" if count>1 else "final")

    def claim_match_dm(self, announcement_id, match, uid):
        """Claim this recipient before any Discord send; never store addresses or passwords."""
        with self.transaction() as s:
            if (s.get("announcement_message")!=announcement_id
                    or s.get("phase") not in ("groups","final")
                    or match in s.get("results",{})
                    or uid in s.get("reserve",[])
                    or uid not in s.get("groups",{}).get(match,[])):
                return False
            attempted=s.setdefault("match_dm_attempts",{}).setdefault(match,[])
            if uid in attempted:
                return False
            attempted.append(uid)
            return True

    def substitute(self, match, outgoing):
        with self.transaction() as s:
            require(s.get("phase") in ("groups","final") and match in s["groups"] and match not in s["results"], "Нет незавершённого матча.")
            require(match!="FINAL" or len(s["groups"])==1,"После квалификации замены финалистов требуют отдельного решения организатора.")
            roster=s["groups"][match]
            require(outgoing in roster and s.get("reserve"),"Игрока нет в составе или резерв пуст.")
            incoming=s["reserve"].pop(0)
            roster[roster.index(outgoing)]=incoming
            if incoming in s["observers"].get(match,[]):
                s["observers"][match].remove(incoming)
            s["substitutions"].append(dict(match=match,outgoing=outgoing,incoming=incoming))
            return incoming

    def schedule_match(self, match, when):
        with self.transaction() as s:
            require(s.get("phase") in ("groups","final") and match in s["groups"] and match not in s["results"], "Нет незавершённого матча с таким кодом.")
            require(when > time.time(), "Матч должен быть в будущем.")
            set_match_slot(s,match,when-MATCH_WARMUP_SECONDS)

    def score(self, match, order, proof, *, scores=None):
        require(1 <= len(proof.strip()) <= 250, "Укажи ссылку, демку или пометку о проверке (до 250 знаков).")
        with self.transaction() as s:
            phase=s.get("phase")
            require((phase=="groups" and match!="FINAL" or phase=="final" and match=="FINAL") and match in s["groups"],"Не тот этап или матч.")
            require(match not in s["results"], "Счёт уже принят. Автоматической перезаписи нет.")
            roster=s["groups"][match]
            require(sorted(roster)==sorted(order), "Укажи все номера из списка матча без повторений. Если есть ничья, сначала реши её по регламенту.")
            s["results"][match]={"order":order,"proof":proof.strip()}
            if scores is not None:
                require(set(scores)==set(order) and all(type(v) is int for v in scores.values()),"Некорректный счёт.")
                s["results"][match]["scores"]=scores
            if match=="FINAL":
                s.update(phase="done", winner=order[0])
            elif all(k in s["results"] for k in s["groups"]):
                s["groups"]["FINAL"]=[uid for k,r in s["results"].items() for uid in r["order"][:s["quotas"][k]]]
                if s.get("automatic_schedule") and "FINAL" not in s["schedule"]:
                    group_starts=(s["schedule"][k] for k in s["groups"] if k!="FINAL" and k in s["schedule"])
                    last_end=max(group_starts)+MATCH_GAME_SECONDS
                    set_match_slot(s,"FINAL",max(last_end,int(time.time())))
                s["phase"]="final"

    def admit_observer(self, match, uid, allow=True):
        with self.transaction() as s:
            require(s.get("phase") in ("groups","final") and match in s["groups"] and match not in s["results"], "Нет незавершённого матча.")
            require(uid not in s["groups"][match],"У этого участника уже есть игровое место.")
            observers=s["observers"].setdefault(match,[])
            if allow and uid not in observers:
                require(len(observers)<8,"В матче уже восемь наблюдателей.")
                observers.append(uid)
            if not allow and uid in observers:
                observers.remove(uid)
