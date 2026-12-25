"""Guild-scoped ARENA1 bot. No privileged Discord intents and no unsolicited posts."""
import asyncio, json, logging, os, re, time
from pathlib import Path
from contextvars import ContextVar
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import aiohttp
import discord
from discord import app_commands
from discord.ext import tasks
from tournament import RULES, RuleError, Tournament, morning_checkin_window, require, steam_id, utc_text, registration_open
from checkin_timing import stage_checkin_times, checkin_lead
from autonomous import advance
from game_control import GameControlError, UnixGameControl, active_binding
from public_stage import MAP_NAMES, MAP_SCREENSHOTS, SITE_URL, public_slug, stage_map, write_public_feed

log = logging.getLogger("arena1")
BASE = Path(__file__).resolve().parent

STEAM_COMMUNITY="https://steamcommunity.com"


def steam_profile_target(value):
    clean=value.strip()
    if clean.startswith(("https://","http://")):
        u=urlsplit(clean)
        require(u.hostname=="steamcommunity.com" and u.netloc.lower()=="steamcommunity.com",
                "Пришли ссылку на профиль с steamcommunity.com или SteamID64.")
        if re.fullmatch(r"/id/[A-Za-z0-9_-]{2,64}/?",u.path):
            return STEAM_COMMUNITY+u.path.rstrip("/")+"/",None
        clean=u.path.strip("/").removeprefix("profiles/")
    sid=steam_id(clean)
    return f"{STEAM_COMMUNITY}/profiles/{sid}/",sid


def parse_steam_profile(content,expected=None):
    match=re.search(r"\bg_rgProfileData\s*=\s*({[^\n]+})\s*;",content)
    if not match:
        return None
    try:
        profile=json.loads(match.group(1))
        sid=steam_id(profile.get("steamid",""))
        name=" ".join(profile["personaname"].split())[:32].strip()
        if not name or expected not in (None,sid):
            return None
        return sid,name
    except (RuleError,ValueError,KeyError,TypeError,AttributeError):
        return None


async def lookup_steam_profile(value):
    url,expected=steam_profile_target(value)
    timeout=aiohttp.ClientTimeout(total=6)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for _ in range(3):
                async with session.get(url,allow_redirects=False) as response:
                    if response.status in (301,302,303,307,308):
                        location=urlsplit(urljoin(url,response.headers.get("Location","")))
                        if location.scheme!="https" or location.netloc.lower()!="steamcommunity.com":
                            break
                        url=location.geturl()
                        continue
                    if response.status==200:
                        body=bytearray()
                        async for chunk in response.content.iter_chunked(16384):
                            body.extend(chunk)
                            if len(body)>1024*1024:
                                return expected,None
                        result=parse_steam_profile(body.decode("utf-8",errors="replace"),expected)
                        if result:
                            return result
                    break
    except (aiohttp.ClientError,asyncio.TimeoutError):
        pass
    return expected,None


def has_organizer_access(interaction, organizer_role):
    user = interaction.user
    return (
        getattr(interaction.guild, "owner_id", None) == user.id
        or interaction.permissions.manage_guild
        or interaction.permissions.administrator
        or user.guild_permissions.manage_guild
        or bool(organizer_role and any(role.id == organizer_role for role in user.roles))
    )


def tournament_ping(text):
    # Only the explicit prefix can notify; organizer copy/player nicknames cannot.
    return "@everyone\n"+discord.utils.escape_mentions(text),discord.AllowedMentions(
        everyone=True,users=False,roles=False,replied_user=False)


def checkin_notice(guild_id,channel_id,message_id,deadline):
    post=f"https://discord.com/channels/{guild_id}/{channel_id}/{message_id}"
    return (f"**ARENA1 FFA · Check-in открыт / Check-in is open**\n"
            f"Подтверди участие до <t:{deadline}:F> кнопкой в [анонсе]({post}) или через `/ffa checkin`.\n"
            f"Confirm by <t:{deadline}:F> in the [announcement]({post}) or use `/ffa checkin`.")


async def sync_morning_checkins_once(client, guild_id, stages, refresh_announcement):
    """Only inspect DBs mapped to configured public tournament channels."""
    for channel_id,stage in stages.items():
        try:
            stage.open_morning_checkin(channel_id)
            state=stage.read()
            now=time.time()
            message_id=state.get("announcement_message")
            if (state.get("phase")!="checkin" or not state.get("morning_checkin")
                    or state.get("morning_notice_claimed") or state.get("announcement_channel")!=channel_id
                    or not message_id or not morning_checkin_window(state.get("event_starts"),now,checkin_lead(state))
                    or not now<state["checkin_until"]):
                continue
            channel=client.get_channel(channel_id) or await client.fetch_channel(channel_id)
            if not callable(getattr(channel,"send",None)):
                continue
            warning=await refresh_announcement(stage)
            if warning:
                log.warning("Morning check-in announcement could not be refreshed")
            deadline=stage.claim_morning_checkin_notice(channel_id,message_id)
            if deadline is None or time.time()>=deadline:
                continue
            text,mentions=tournament_ping(checkin_notice(guild_id,channel_id,message_id,deadline))
            try:
                await channel.send(text,nonce=f"ci-{message_id}",allowed_mentions=mentions)
            except Exception as e:
                # A Discord timeout may follow a successful send. A durable claim
                # avoids repeating a public notification after restart or timeout.
                log.warning("Morning check-in notification not confirmed; not resending (%s)",type(e).__name__)
        except Exception as e:
            # Before a send is claimed, a channel/read failure is safe to retry.
            log.warning("Morning check-in synchronization failed (%s)",type(e).__name__)


def make_bot(guild_id, organizer_role, db, channel_databases=None, public_file=None, public_channels=(), test_channels=(), *, game_control=None, game_channel=None, autonomous=False):
    from sys import path
    path.insert(0,str(BASE.parent/"ffa-seeding"))
    from server import qlstats
    intents=discord.Intents.none()
    intents.guilds=True  # Keeps guild ownership and roles current; not a privileged intent.
    client=discord.Client(intents=intents,allowed_mentions=discord.AllowedMentions.none())
    tree=app_commands.CommandTree(client, fallback_to_global=False)
    guild=discord.Object(id=guild_id)
    player=app_commands.Group(name="ffa",description="ARENA1 FFA tournament / Чемпионат")
    admin=app_commands.Group(name="ffa-admin",description="Управление чемпионатом ARENA1")
    access={}
    stage_access={}
    pending_stage_access={}
    closed_access=set()
    announcement_lock=asyncio.Lock()
    game_lock=asyncio.Lock()
    channel_databases=channel_databases or {}
    public_channels=set(public_channels)
    test_channels=set(test_channels)
    require(not test_channels & public_channels,"Тестовые каналы не могут быть публичными.")
    require(test_channels <= channel_databases.keys(),"Тестовому каналу нужна отдельная база этапа.")
    public_stages={cid:stage for cid,stage in channel_databases.items() if cid in public_channels}
    primary_channel=db.read().get("announcement_channel")
    if primary_channel in public_channels:
        public_stages.setdefault(primary_channel,db)

    require(not autonomous or game_control, "Автоматический турнир требует выделенного игрового моста.")
    require(not game_control or game_channel in public_stages,
            "Управление Quake требует отдельного явно указанного публичного турнирного канала.")

    stage_selection=ContextVar("arena1_stage_channel",default=None)

    def event_channel(i):
        return stage_selection.get() or getattr(i,"channel_id",None)

    def event_db(i):
        return channel_databases.get(event_channel(i),db)

    async def in_stage(i,channel_id,callback,*args):
        token=stage_selection.set(channel_id)
        try:
            return await callback(i,*args)
        finally:
            stage_selection.reset(token)

    def access_key(i,match):
        return str(event_db(i).filename),match

    def common_key(stage,state):
        return str(stage.filename),state.get("announcement_message")

    def valid_address(a):
        return bool(re.fullmatch(r"[a-zA-Z0-9.-]+:[0-9]{1,5}",a) and 1<=int(a.rsplit(":",1)[1])<=65535)

    def valid_credentials(a,pw):
        return valid_address(a) and bool(re.fullmatch(r"[A-Za-z0-9_.!+-]{4,50}",pw))

    def match_credentials(stage,state,match,uid):
        key=str(stage.filename),match
        if key in closed_access:
            return None
        if key in access:
            return access[key]
        if game_control and state.get("announcement_channel")==game_channel:
            return None
        if state.get("announcement_channel") not in test_channels and uid in state.get("groups",{}).get(match,[]):
            return stage_access.get(common_key(stage,state))
        return None

    def controlled_binding(stage,state,match,op):
        binding=active_binding(state,game_channel,match,op=op)
        observers={stage.player_profile(uid)[1] for uid in state.get("observers",{}).get(match,[])}
        binding["spectators"]=sorted({sid for sid in observers if sid and sid not in binding["steam"]})
        return binding

    def en(i):
        lang=getattr(i,"locale",None)
        return str(getattr(lang,"value",lang or "ru")).lower()!="ru"

    def local(i, ru, english):
        return english if en(i) else ru

    player_errors={
        "Команда доступна на сервере ARENA1.":"This action is available on the ARENA1 server.",
        "Регистрация закрыта.":"Registration is closed.",
        "Check-in сейчас закрыт.":"Check-in is closed.",
        "Для check-in нужна заявка.":"Register before checking in.",
        "На этот SteamID уже есть заявка.":"This Steam ID is already registered.",
        "К этому Discord-профилю уже привязан другой Steam-аккаунт. Используй привязанный Steam.":"A different Steam account is already linked to this Discord profile. Use the linked Steam account.",
        "Очередь заполнена. Обратись к организатору.":"The waiting list is full. Contact the organizer.",
        "Список заявок доступен зарегистрированным игрокам.":"The player list is available to registered players.",
        "Эта форма для другого игрока.":"This form belongs to another player.",
        "Эта кнопка для другого игрока.":"This button belongs to another player.",
        "Пришли ссылку на профиль с steamcommunity.com или SteamID64.":"Enter a steamcommunity.com profile link or SteamID64.",
        "Steam не подтвердил короткую ссылку. Пришли ссылку /profiles/… с числовым ID или SteamID64.":"Steam did not resolve the link. Enter the numeric profile link or SteamID64.",
    }

    def localized_error(i,error):
        text=str(error)
        return player_errors.get(text,text) if en(i) else text

    async def reply(i, message, *, private=True, mentions=None):
        if len(message)>1900:
            message=message[:1885]+"\n…"
        options={"ephemeral":private}
        if mentions is not None:
            options["allowed_mentions"]=mentions
        if i.response.is_done():
            await i.followup.send(message,**options)
        else:
            await i.response.send_message(message,**options)

    async def public_stage_notice(state,text):
        cid=state.get("announcement_channel")
        if not (public_file and cid in public_channels and state.get("announcement_message")):
            return None
        try:
            channel=client.get_channel(cid) or await client.fetch_channel(cid)
            text,mentions=tournament_ping(text)
            await channel.send(text,allowed_mentions=mentions)
        except (discord.HTTPException, OSError, asyncio.TimeoutError):
            return "Discord не подтвердил уведомление в канале турниров."
        return None

    def member(i):
        require(i.guild_id==guild_id and isinstance(i.user,discord.Member),"Команда доступна на сервере ARENA1.")
        return str(i.user.id)

    def organizer(i):
        member(i)
        require(has_organizer_access(i,organizer_role),"Только организатор ARENA1.")

    def nick(s, uid):
        return discord.utils.escape_markdown(s["players"][uid]["name"])

    def match_label(s,k,english=False):
        when=s["schedule"].get(k)
        label=("Final" if k=="FINAL" else f"Group {k}") if english else ("Финал" if k=="FINAL" else f"Группа {k}")
        join=s.get("join_schedule",{}).get(k)
        start=f" · <t:{when}:F>" if when else (" · time to be announced" if english else " · время не назначено")
        if join:
            start+=f" · {'Join / warm-up' if english else 'Вход / разминка'} <t:{join}:t>"
        return label+start

    def groups_text(s):
        return "\n\n".join(
            "**"+match_label(s,k)+"**"+(f" · выходят: {s['quotas'][k]}" if k in s["quotas"] else "")+
            "\n"+"\n".join(f"{n}. {nick(s,uid)}" for n,uid in enumerate(row,1))
            for k,row in s["groups"].items()
        )

    @player.command(name="rules",description="Регламент и текущий этап / Rules and status")
    async def rules(i:discord.Interaction):
        member(i);s=event_db(i).read()
        stage={"registration":"регистрация открыта","checkin":"идёт check-in","groups":"групповой этап","final":"финал","done":"турнир завершён","cancelled":"турнир отменён"}.get(s.get("phase"),"регистрация ещё не открыта")
        if s.get("phase")=="checkin":
            stage+=f" до <t:{s['checkin_until']}:F>" if time.time()<s["checkin_until"] else " завершён, ждём жеребьёвку"
        if checkin_line:=checkin_schedule_text(s):
            stage+="\n"+checkin_line
        await reply(i,f"**ARENA1 FFA** · {stage}\n{RULES}\nДо 32 игроков. При полном наборе 4×8, топ-2 из каждой группы. Правила: https://arena1.gg/")

    async def save_registration(i,sid,manual_name="",steam_name=None):
        uid=member(i)
        name=event_db(i).register(uid,manual_name,sid,steam_nickname=steam_name)
        shown=discord.utils.escape_markdown(name)
        source=local(i,"Ник взят из Steam.","Nickname imported from Steam.") if steam_name else local(i,"Ник сохранён в профиле.","Nickname saved in your profile.")
        state=event_db(i).read()
        if state["players"][uid]["checked"]:
            next_step=local(i,"Твой check-in сохранён.","Your check-in is still confirmed.")
        elif state["phase"]=="checkin":
            next_step=local(i,"Теперь нажми «Подтвердить участие» в анонсе или введи /ffa checkin.",
                              "Now select Check in in the announcement or use /ffa checkin.")
        else:
            next_step=local(i,"Когда откроется check-in, подтверди участие.","Check in when it opens.")
        await reply(i,local(i,
            f"Заявка сохранена: {shown}. {source} {next_step} Заявка не гарантирует место.",
            f"Registration saved: {shown}. {source} {next_step} Registration does not guarantee a spot."))

    @player.command(name="register",description="Записаться; Steam нужен только при первой заявке")
    async def register(i:discord.Interaction,steam:str|None=None):
        uid=member(i)
        stage=event_db(i)
        require(registration_open(stage.read()),"Регистрация закрыта.")
        saved,bound=stage.player_profile(uid)
        if not steam:
            if not bound:
                await i.response.send_modal(RegistrationForm(uid,en(i)))
                return
            await i.response.defer(ephemeral=True)
            await save_registration(i,bound)
            return
        await i.response.defer(ephemeral=True)
        sid,profile_name=await lookup_steam_profile(steam)
        require(sid,"Steam не подтвердил короткую ссылку. Пришли ссылку /profiles/… с числовым ID или SteamID64.")
        if not profile_name and not saved:
            await i.followup.send(
                local(i,"Steam не отдал имя, и сохранённого ника ещё нет. Укажи игровой ник, чтобы завершить заявку.",
                      "Steam did not return a nickname. Enter an in-game nickname to finish registering."),
                view=MissingNicknameView(uid,sid,en(i)),ephemeral=True,
            )
            return
        await save_registration(i,sid,steam_name=profile_name)

    @player.command(name="nickname",description="Изменить игровой ник в профиле и результатах")
    async def set_nickname(i:discord.Interaction,nickname:str):
        name=event_db(i).update_nickname(member(i),nickname)
        await reply(i,f"Новый игровой ник: {discord.utils.escape_markdown(name)}. В прошлых результатах сменится имя, не места или счёт.")

    @player.command(name="withdraw",description="Отозвать заявку до жеребьёвки")
    async def withdraw(i:discord.Interaction):
        event_db(i).withdraw(member(i));await reply(i,"Заявка отозвана.")

    @player.command(name="checkin",description="Подтвердить участие перед жеребьёвкой")
    async def checkin(i:discord.Interaction):
        event_db(i).checkin(member(i));await reply(i,local(i,"Check-in принят. Проверь свою группу или резерв через /ffa status после жеребьёвки.",
                                                              "Check-in confirmed. After the draw, use /ffa status to see your group or reserve position."))

    @player.command(name="status",description="Моя заявка, группа, матч или резерв")
    async def status(i:discord.Interaction):
        uid=member(i);s=event_db(i).read()
        lines=["Доступ организатора: есть. Команды управления: /ffa-admin."] if has_organizer_access(i,organizer_role) else []
        if not s or uid not in s["players"]:
            lines.append("Заявки игрока нет. Для управления турниром она не нужна." if lines else
                         "У тебя нет заявки игрока. Роль наблюдателя или стримера согласуй с организатором.")
            await reply(i,"\n".join(lines));return
        lines.append("Check-in принят." if s["players"][uid]["checked"] else "Заявка есть, check-in не пройден.")
        if uid in s.get("reserve",[]):
            lines.append(f"Резерв: позиция {s['reserve'].index(uid)+1}.")
        for match,roster in s["groups"].items():
            if uid in roster:lines.append(match_label(s,match))
        await reply(i,"\n".join(lines))

    async def send_entrants(i,s,admin_view=False):
        players=sorted(s.get("players",{}).values(),key=lambda player:player["priority"])
        checked=sum(bool(p["checked"]) for p in players)
        title=local(i,f"**Заявки на ARENA1 FFA: {len(players)}** · подтвердили явку: {checked}",
                    f"**ARENA1 FFA sign-ups: {len(players)}** · checked in: {checked}")
        if not players:
            await reply(i,title+local(i,"\nЗаявок пока нет.","\nNo sign-ups yet."));return
        chunk=title+local(i,"\nЗаявка ещё не означает допуск к матчу.","\nRegistration does not guarantee a match slot.")
        for number,entry in enumerate(players,1):
            name=discord.utils.escape_markdown(entry["name"])
            mark=(" · check-in подтверждён" if entry["checked"] else " · без check-in") if admin_view else ""
            line=f"\n{number}. {name}{mark}"
            if len(chunk)+len(line)>1850:
                await reply(i,chunk)
                chunk=local(i,"**Заявки ARENA1 FFA · продолжение**","**ARENA1 FFA sign-ups · continued**")
            chunk+=line
        await reply(i,chunk)

    @player.command(name="participants",description="Посмотреть игровые ники подавших заявку")
    async def participants(i:discord.Interaction):
        uid=member(i)
        s=event_db(i).read()
        require(uid in s.get("players",{}) or has_organizer_access(i,organizer_role),
                "Список заявок доступен зарегистрированным игрокам.")
        await send_entrants(i,s)

    @player.command(name="connect",description="Получить доступ к своему матчу личным ответом")
    async def connect(i:discord.Interaction,match:str):
        uid=member(i);match=match.strip().upper();s=event_db(i).read()
        require(match in s.get("groups",{}) and match not in s["results"], "Нет незавершённого матча.")
        require(uid in s["groups"][match] or uid in s.get("observers",{}).get(match,[]),"Ты не допущен к этому матчу.")
        stage=event_db(i)
        credentials=match_credentials(stage,s,match,uid)
        require(credentials,"Организатор ещё не открыл вход.")
        if game_control and s.get("announcement_channel")==game_channel:
            if uid not in s["groups"][match]:
                require(stage.player_profile(uid)[1],"Наблюдателю нужен проверенный SteamID в профиле. Обратись к организатору.")
            await i.response.defer(ephemeral=True)
            try:
                snapshot=controlled_binding(stage,s,match,"status")
                state=await game_control.request(snapshot)
                require(state.get("phase") in ("warming","armed","running"),"Выдача пароля для этого матча сейчас закрыта.")
                fresh=stage.read()
                require(controlled_binding(stage,fresh,match,"status")==snapshot and match not in fresh["results"]
                        and (uid in fresh["groups"][match] or uid in fresh.get("observers",{}).get(match,[]))
                        and match_credentials(stage,fresh,match,uid)==credentials,
                        "Доступ изменился. Попробуй /ffa connect заново.")
            except GameControlError as e:
                raise RuleError(str(e)) from None
        addr,secret=credentials
        mode="Игровое место: войди как игрок, после проверки нажми Ready." if uid in s["groups"][match] else "Место наблюдателя: оставайся в Spectate."
        await reply(i,f"{mode}\nАдрес: \u0060{addr}\u0060\nПароль: \u0060{secret}\u0060\nНе пересылай и не показывай в эфире.")

    @admin.command(name="open",description="Заполнить форму и опубликовать анонс этапа в этом канале")
    @app_commands.describe(map_name="Карта этапа. Оставь пустым, чтобы открыть список.")
    @app_commands.choices(map_name=[app_commands.Choice(name=name,value=key) for key,name in MAP_NAMES.items()]
                                  + [app_commands.Choice(name="Без карты / No map",value="none")])
    async def open_event(i:discord.Interaction,map_name:str|None=None):
        organizer(i)
        s=event_db(i).read()
        require(not s or (s.get("phase")=="registration" and not s.get("announcement_message")),
                "У этого этапа уже есть анонс или регистрация завершена.")
        channel_id=event_channel(i)
        if map_name is None:
            await choose_announcement_map(i,channel_id,s)
            return
        require(map_name=="none" or map_name in MAP_NAMES,"Карта не поддерживается в анонсах.")
        await i.response.send_modal(AnnouncementForm(channel_id,map_name=map_name if map_name in MAP_NAMES else None))

    @admin.command(name="announce-refresh",description="Обновить опубликованный анонс этапа, не создавая новый")
    async def refresh_event_announcement(i:discord.Interaction):
        organizer(i)
        require(event_db(i).read().get("announcement_message"),"У этапа ещё нет опубликованного анонса.")
        await i.response.defer(ephemeral=True)
        await reply(i,await refresh_announcement(event_db(i)) or "Анонс обновлён.")

    def clear_event_access(stage):
        for key in list(access):
            if key[0]==str(stage.filename):
                access.pop(key,None)

        file=str(stage.filename)
        for values in (stage_access,pending_stage_access):
            for key in tuple(values):
                if key[0]==file:
                    values.pop(key,None)
        closed_access.difference_update([key for key in closed_access if key[0]==file])

    @admin.command(name="cancel",description="Отменить этап и закрыть запись, не удаляя заявки и результаты")
    async def cancel_event(i:discord.Interaction,confirm:bool=False):
        organizer(i)
        stage=event_db(i);s=stage.read()
        require(s.get("phase") in ("registration","checkin","groups","final"),"Нет активного этапа для отмены.")
        title=discord.utils.escape_markdown(s["title"])
        if not confirm:
            await reply(i,f"Этап: **{title}**. Для отмены повтори /ffa-admin cancel с confirm:true. Заявки и результаты сохранятся.");return
        stage.cancel(s["title"])
        clear_event_access(stage)
        await i.response.defer(ephemeral=True)
        warning=await refresh_announcement(stage)
        notification=await public_stage_notice(s,f"**{title}** · Этап отменён / Stage cancelled.")
        warning="\n".join(x for x in (warning,notification) if x)
        await reply(i,f"Этап **{title}** отменён. Запись и check-in закрыты; данные сохранены."
                    +("\n"+warning if warning else ""))

    @admin.command(name="archive",description="Архивировать отменённый или завершённый этап и освободить канал")
    async def archive_event(i:discord.Interaction,confirm:bool=False):
        organizer(i)
        stage=event_db(i);s=stage.read()
        require(s.get("phase") in ("done","cancelled"),"Сначала заверши или отмени этап.")
        title=discord.utils.escape_markdown(s["title"])
        if not confirm:
            await reply(i,f"Этап: **{title}**. Повтори /ffa-admin archive с confirm:true. Анонс не удалится, канал освободится.");return
        await i.response.defer(ephemeral=True)
        warning=await refresh_announcement(stage,allow_missing=True)
        require(not warning,"Архив не изменён: не удалось снять кнопки с анонса. "+(warning or ""))
        number=stage.archive_current(s)
        clear_event_access(stage)
        await reply(i,f"Этап **{title}** сохранён в архиве под номером {number}. В этом канале можно открыть новый этап.")

    @admin.command(name="archive-list",description="Посмотреть архив этапов этого канала")
    async def archived_events(i:discord.Interaction):
        organizer(i)
        rows=event_db(i).archives()
        if not rows:
            await reply(i,"Архив этого канала пуст.");return
        await send_lines(i,"**Архив этапов**",[
            f"#{number} · {discord.utils.escape_markdown(title)} · {'отменён' if phase=='cancelled' else 'завершён'} · <t:{date}:d>"
            for number,date,title,phase in rows
        ])

    @admin.command(name="archive-results",description="Посмотреть результаты архивного этапа по номеру")
    async def archived_results(i:discord.Interaction,number:int):
        organizer(i)
        s=event_db(i).archive_by_number(number)
        heading=f"**{discord.utils.escape_markdown(s['title'])}** · архив #{number}"
        if not s.get("results"):
            await reply(i,heading+"\nРезультатов матчей нет.");return
        lines=[]
        for k,row in s["results"].items():
            lines.append(f"**{match_label(s,k)}**")
            lines.extend(f"{n}. {nick(s,uid)}" for n,uid in enumerate(row["order"],1))
        await send_lines(i,heading,lines)

    async def send_lines(i,heading,lines):
        chunk=heading
        for line in lines:
            if len(chunk)+len(line)+1>1850:
                await reply(i,chunk)
                chunk="**Продолжение**"
            chunk+="\n"+line
        await reply(i,chunk)

    @admin.command(name="checkin",description="Открыть check-in до одного часа перед стартом")
    async def start_checkin(i:discord.Interaction):
        organizer(i);d=event_db(i).open_checkin()
        await i.response.defer(ephemeral=True)
        warning=await refresh_announcement(event_db(i))
        s=event_db(i).read()
        notification=await public_stage_notice(s,checkin_notice(
            guild_id,s.get("announcement_channel"),s.get("announcement_message"),d))
        warning="\n".join(x for x in (warning,notification) if x)
        line=("В анонсе появилась кнопка «Подтвердить участие»." if s.get("announcement_message") and not warning
              else "Игроки могут подтвердить участие через /ffa checkin.")
        await reply(i,f"Check-in открыт до <t:{d}:F>. {line}"+("\n"+warning if warning else ""))

    @admin.command(name="entrants",description="Посмотреть число заявок и кто прошёл check-in")
    async def entrants(i:discord.Interaction):
        organizer(i)
        await send_entrants(i,event_db(i).read(),admin_view=True)

    def dm_match_text(state,match,credentials):
        title=discord.utils.escape_markdown(state["title"])
        addr,pw=credentials
        label="Final / Финал" if match=="FINAL" else f"Group / Группа {match}"
        when=state.get("schedule",{}).get(match)
        join=state.get("join_schedule",{}).get(match) or (when-600 if when else None)
        timing=(f"<t:{when}:D>\n<t:{join}:t> — Join & warm up / Вход и разминка\n"
                f"<t:{when}:t> — Match starts / Начало матча" if when else
                "See Schedule in Discord / Точное время появится в расписании Discord")
        return (f"**ARENA1 FFA · {title} · {label}**\n{timing}\n"
                f"Server / Сервер: `{addr}`\nPassword / Пароль: `{pw}`\n\n"
                f"Quake Live console / Консоль Quake Live:\n`/password {pw}`\n`/connect {addr}`\n\n"
                f"Join as a player. After warm-up, press Ready; the match starts when all players are ready.\n"
                f"Зайди как игрок. После разминки нажми Ready: матч начнётся, когда готовы все игроки.\n"
                f"Do not share or stream the password. / Не пересылай пароль и не показывай его на стриме.")

    async def send_stage_dms(i,stage,state,matches=None):
        channel=state.get("announcement_channel")
        if (not channel or event_channel(i)!=channel or channel in test_channels
                or getattr(i,"channel_id",None) in test_channels
                or state.get("phase") not in ("groups","final") or not state.get("announcement_message")
                or common_key(stage,state) not in stage_access):
            return ""
        sent=failed=0
        message_id=state["announcement_message"]
        for match,players in state.get("groups",{}).items():
            if (matches is not None and match not in matches) or match in state.get("results",{}):
                continue
            for uid in players:
                fresh=stage.read()
                if fresh.get("announcement_message")!=message_id or common_key(stage,fresh) not in stage_access:
                    return dm_counts(sent,failed)
                credentials=match_credentials(stage,fresh,match,uid)
                if not credentials or not stage.claim_match_dm(message_id,match,uid):
                    continue
                try:
                    recipient=client.get_user(int(uid)) or await client.fetch_user(int(uid))
                    fresh=stage.read()
                    # Recheck after an awaited lookup in case the roster or stage changed.
                    if (fresh.get("announcement_message")!=message_id or fresh.get("phase") not in ("groups","final")
                            or common_key(stage,fresh) not in stage_access or match in fresh.get("results",{})
                            or uid not in fresh.get("groups",{}).get(match,[]) or uid in fresh.get("reserve",[])):
                        continue
                    credentials=match_credentials(stage,fresh,match,uid)
                    if not credentials:
                        continue
                    await recipient.send(dm_match_text(fresh,match,credentials),allowed_mentions=discord.AllowedMentions.none())
                    sent+=1
                except (discord.HTTPException,asyncio.TimeoutError,OSError):
                    failed+=1
        return dm_counts(sent,failed)

    def dm_counts(sent,failed):
        if not(sent or failed):
            return ""
        return (f"\nЛичные сообщения: отправлено {sent}, недоступно {failed}. "
                "Игроки могут получить данные командой /ffa connect.")

    @admin.command(name="stage-access",description="Передать реальный адрес и пароль игрового сервера для личной рассылки")
    async def prepare_stage_access(i:discord.Interaction):
        require(not game_control or event_channel(i)!=game_channel,
                "Для управляемого сервера используй /ffa-admin game prepare.")
        organizer(i)
        stage=event_db(i);s=stage.read();channel=event_channel(i)
        require(channel not in test_channels and getattr(i,"channel_id",None) not in test_channels,
                "В тестовых каналах личная рассылка выключена.")
        require(s.get("announcement_channel")==channel and s.get("announcement_message")
                and s.get("phase") in ("registration","checkin","groups","final"),"Выбери опубликованный активный этап.")
        message_id=s["announcement_message"]

        owner=str(i.user.id)
        key=common_key(stage,s)

        def active_state(k):
            require(str(k.user.id)==owner,"Эта форма открыта другим организатором.")
            organizer(k)
            current=stage.read()
            require(event_db(k) is stage and getattr(k,"channel_id",None) not in test_channels
                    and current.get("announcement_message")==message_id
                    and current.get("announcement_channel")==channel
                    and current.get("phase") in ("registration","checkin","groups","final"),
                    "Этап изменился. Открой форму заново.")
            return current

        class ConfirmStagePassword(discord.ui.View):
            def __init__(self,proposal):
                super().__init__(timeout=300)
                self.proposal=proposal

            async def on_timeout(self):
                if pending_stage_access.get(key) is self.proposal:
                    pending_stage_access.pop(key,None)

            @discord.ui.button(label="Пароль установлен",style=discord.ButtonStyle.success)
            async def installed(self,j,button):
                async def save(k):
                    current=active_state(k)
                    require(pending_stage_access.get(key) is self.proposal,"Подтверждение устарело. Открой форму заново.")
                    pending_stage_access.pop(key)
                    stage_access[key]=self.proposal
                    self.stop()
                    await k.response.edit_message(content="Пароль подтверждён. Готовлю личные сообщения для назначенных игроков.",
                                                  view=None)
                    counts=await send_stage_dms(k,stage,current)
                    await reply(k,"Общий доступ включён до перезапуска. "
                                "Доступ конкретного матча имеет приоритет; уже высланные сообщения не повторяются."+counts)
                await button_action(j,in_stage,channel,save)

        class StageAccessModal(discord.ui.Modal,title="Доступ к игровому серверу"):
            address=discord.ui.TextInput(label="Игровой сервер host:port",max_length=100)
            password=discord.ui.TextInput(label="Текущий пароль игрового сервера",max_length=50)

            def __init__(self):
                super().__init__()
                previous=pending_stage_access.get(key) or stage_access.get(key)
                if previous:
                    self.address.default=previous[0]

            async def on_submit(self,j):
                async def preview(k):
                    active_state(k)
                    a,pw=self.address.value.strip(),self.password.value.strip()
                    require(valid_credentials(a,pw),"Проверь адрес и пароль. Пароль: 4–50 знаков без пробелов.")
                    # Credentials already belong to the game server. Do not echo them to the organizer.
                    proposal=(a,pw)
                    pending_stage_access[key]=proposal
                    # Disable the common fallback while the organizer may be changing the real password.
                    stage_access.pop(key,None)
                    await k.response.send_message(
                        f"Игровой сервер: `{a}`. "
                        "Убедись, что введённый пароль уже установлен на игровом сервере, "
                        "и нажми «Пароль установлен». До подтверждения бот не отправит пароль.",
                        view=ConfirmStagePassword(proposal),ephemeral=True)

                await button_action(j,in_stage,channel,preview)

        await i.response.send_modal(StageAccessModal())

    @admin.command(name="draw",description="Провести жеребьёвку после check-in; код и квоты автоматически")
    async def draw(i:discord.Interaction):
        organizer(i);s=event_db(i).read()
        require(s.get("phase")=="checkin" and time.time()>=s["checkin_until"],"Дождись завершения check-in.")
        ids=[p["steam"] for p in sorted(s["players"].values(),key=lambda v:v["priority"]) if p["checked"]][:s["cap"]]
        await i.response.defer(ephemeral=True)
        try:
            test_stage=event_channel(i) in test_channels
            items=await asyncio.to_thread(qlstats,ids) if len(ids)>8 and not test_stage else []
            ratings={v["id"]:v["elo"] for v in items if v["games"]>=5}
            note=("Тестовый этап: жеребьёвка без запроса рейтингов." if test_stage
                  else f"Публичный FFA Elo есть у {len(ratings)} из {len(ids)}.")
        except (OSError,ValueError,RuntimeError):
            ratings={};note="QLStats недоступен: игроки распределены без рейтингов."
        except Exception:
            log.warning("QLStats lookup failed; using unrated draw")
            ratings={};note="QLStats недоступен: игроки распределены без рейтингов."
        await asyncio.to_thread(event_db(i).draw,ratings=ratings)
        warning=await refresh_announcement(event_db(i))
        if warning:
            await reply(i,warning)
        state=event_db(i).read()
        await send_lines(i,note+f"\nКод жеребьёвки: `{state['seed']}`",groups_text(state).splitlines())
        delivered=await send_stage_dms(i,event_db(i),state)
        if delivered:
            await reply(i,delivered.strip())

    @admin.command(name="schedule",description="Назначить время матча: YYYY-MM-DD HH:MM UTC")
    async def schedule(i:discord.Interaction,match:str,starts_utc:str):
        organizer(i);d=utc_text(starts_utc); match=match.strip().upper(); stage=event_db(i)
        stage.schedule_match(match,d)
        await reply(i,match_label(stage.read(),match)+". Остальные матчи не сдвинулись. /ffa-admin publish для публикации в канале.")

    @admin.command(name="observer",description="Допустить или убрать наблюдателя/стримера для конкретного матча")
    async def observer(i:discord.Interaction,match:str,user:discord.Member,admit:bool=True):
        organizer(i);event_db(i).admit_observer(match.strip().upper(),str(user.id),admit);await reply(i,"Список наблюдателей обновлён.")

    @admin.command(name="substitute",description="До начала матча заменить неявившегося следующим из резерва")
    async def substitute(i:discord.Interaction,match:str,withdrawn:discord.Member):
        organizer(i);k=match.strip().upper()
        state=event_db(i).read()
        require(all(not match_credentials(event_db(i),state,k,uid) for uid in state.get("groups",{}).get(k,[])),
                "Сначала закрой выдачу пароля и смени пароль на сервере.")
        uid=event_db(i).substitute(k,str(withdrawn.id))
        await reply(i,f"Состав обновлён: {nick(event_db(i).read(),uid)} вошёл из резерва. Опубликуй изменения отдельно.")

    @admin.command(name="access",description="Открыть личную выдачу адреса и пароля для матча")
    async def open_access(i:discord.Interaction,match:str):
        require(not game_control or event_channel(i)!=game_channel,
                "Для управляемого сервера используй /ffa-admin game prepare.")
        organizer(i); match=match.strip().upper();s=event_db(i).read()
        require(match in s.get("groups",{}) and match not in s["results"],"Нет незавершённого матча.")
        # Avoid leaking password in command invocation; accept it in a modal.
        class AccessModal(discord.ui.Modal,title="Доступ к матчу"):
            address=discord.ui.TextInput(label="Сервер host:port",max_length=100)
            password=discord.ui.TextInput(label="Пароль матча",max_length=50)
            async def on_submit(self,j):
                try:
                    organizer(j)
                    require(event_db(j) is event_db(i),"Открой форму в канале выбранного этапа.")
                    state=event_db(j).read()
                    require(match in state.get("groups",{}) and match not in state["results"],"Матч уже закрыт.")
                    a=self.address.value.strip();pw=self.password.value.strip()
                    require(valid_credentials(a,pw),"Проверь адрес и пароль. Пароль: 4–50 знаков без пробелов.")
                    access[access_key(j,match)]=(a,pw)
                    closed_access.discard(access_key(j,match))
                    await reply(j,"Адрес и пароль доступны только допущенным через /ffa connect.")
                except RuleError as e:
                    await reply(j,str(e))
        await i.response.send_modal(AccessModal())

    @admin.command(name="access-close",description="Закрыть выдачу пароля матча")
    async def close_access(i:discord.Interaction,match:str):
        organizer(i); match=match.strip().upper()
        require(match in event_db(i).read().get("groups",{}),"Матч не найден.")
        key=access_key(i,match)
        access.pop(key,None)
        closed_access.add(key)
        await reply(i,"Выдача закрыта. На игровом сервере меняй пароль отдельно.")

    @admin.command(name="match",description="Посмотреть нумерованный состав конкретного матча")
    async def show_match(i:discord.Interaction,match:str):
        organizer(i);s=event_db(i).read();k=match.strip().upper()
        require(k in s.get("groups",{}),"Матч не найден.")
        await reply(i,match_label(s,k)+"\n"+"\n".join(f"{n}. {nick(s,u)}" for n,u in enumerate(s["groups"][k],1)))

    @admin.command(name="result",description="Утвердить места по номерам из /ffa-admin match и приложить основание")
    async def result(i:discord.Interaction,match:str,places:str,proof:str):
        organizer(i);s=event_db(i).read();k=match.strip().upper()
        require(k in s.get("groups",{}),"Матч не найден.")
        require(re.fullmatch(r"[1-8](?:\s*,\s*[1-8]){0,7}",places.strip()),"Введи номера в порядке финиша: 2,1,4,3.")
        roster=s["groups"][k];positions=[int(v)-1 for v in places.split(",")]
        require(all(n<len(roster) for n in positions),"В списке есть номер вне состава.")
        await accept_match_score(i,k,[roster[n] for n in positions],proof)

    async def accept_match_score(i,k,order,proof):
        event_db(i).score(k,order,proof);access.pop(access_key(i,k),None)
        s=event_db(i).read()
        msg="Места утверждены."
        formed_final=s["phase"]=="final" and k!="FINAL"
        if formed_final:msg+=" Состав финала готов."
        if s["phase"]=="done":
            clear_event_access(event_db(i))
            msg+=f" Победитель: {nick(s,s['winner'])}."
        await reply(i,msg)
        if formed_final:
            delivered=await send_stage_dms(i,event_db(i),s,{"FINAL"})
            if delivered:
                await reply(i,delivered.strip())

    game=app_commands.Group(name="game",description="Закрытое управление турнирным сервером Quake")

    def game_admin(i):
        organizer(i)
        require(game_control and getattr(i,"channel_id",None)==game_channel and event_channel(i)==game_channel,
                "Управление Quake доступно только в настроенном канале официального турнира.")
        require(getattr(i.guild,"owner_id",None)==i.user.id
                or bool(organizer_role and any(role.id==organizer_role for role in i.user.roles)),
                "Нужна роль организатора турнира; общего права Manage Server недостаточно.")

    async def game_operation(i,match,op,confirm=False):
        game_admin(i)
        stage=event_db(i)
        match=match.strip().upper()
        await i.response.defer(ephemeral=True)
        async with game_lock:
            try:
                state=stage.read()
                binding=controlled_binding(stage,state,match,op)
                key=access_key(i,match)
                if op in {"prepare","close"}:
                    access.pop(key,None)
                    closed_access.add(key)
                response=await game_control.request(binding)
                fresh=stage.read()
                latest=active_binding(fresh,game_channel,match,op="status")
                require(all(latest[k]==binding[k] for k in ("message","match","map","steam")),
                        "Этап или состав изменился во время запроса. Выдача пароля не открыта.")
            except GameControlError as e:
                raise RuleError(str(e)) from None
            if op=="prepare":
                access[key]=(game_control.address,response["password"])
                closed_access.discard(key)
                text=f"Матч {match}: карта {binding['map']} и новый пароль подтверждены. Состав и допущенные наблюдатели получают доступ через /ffa connect."
            elif op=="arm":
                text=f"Состав матча {match} подтверждён. Игроки нажимают Ready в Quake; принудительного старта нет."
            elif op=="close":
                text=f"Вход в матч {match} закрыт, пароль заменён."
            elif op=="result":
                rows=sorted(response["rows"],key=lambda row:-row["score"])
                roster={fresh["players"][uid]["steam"]:uid for uid in fresh["groups"][match]}
                if confirm:
                    await accept_match_score(i,match,[roster[r["steam"]] for r in rows],f"Quake Live MATCH_REPORT {response['guid']}")
                    return
                text=f"Матч {match}: результат сервера (ещё не сохранён).\n"
                text+="\n".join(f"{n}. {nick(fresh,roster[r['steam']])}: {r['score']}" for n,r in enumerate(rows,1))
                text+="\nДля записи результата повтори /ffa-admin game result с confirm:true."
            else:
                phase={"warming":"разминка под контролем","armed":"ждём Ready","running":"игра идёт",
                       "finished":"завершён","review":"нужна ручная сверка","locked":"вход закрыт"}[response["phase"]]
                text=f"Матч {match} · {binding['map']} · {phase}."
            await reply(i,text)

    @game.command(name="prepare",description="Загрузить карту этапа и открыть защищённую разминку")
    async def prepare_game(i:discord.Interaction,match:str,confirm:bool=False):
        game_admin(i)
        require(confirm,"Подтверди смену карты и пароля параметром confirm:true.")
        await game_operation(i,match,"prepare")

    @game.command(name="status",description="Проверить настоящий игровой сервер и привязку матча")
    async def status_game(i:discord.Interaction,match:str):
        await game_operation(i,match,"status")

    @game.command(name="ready",description="Разрешить штатный старт после сверки SteamID. Все нажимают Ready.")
    async def ready_game(i:discord.Interaction,match:str,confirm:bool=False):
        game_admin(i)
        require(confirm,"Подтверди разрешение Ready параметром confirm:true.")
        await game_operation(i,match,"arm")

    @game.command(name="result",description="Посмотреть или подтвердить результат из Quake Live")
    async def result_game(i:discord.Interaction,match:str,confirm:bool=False):
        await game_operation(i,match,"result",confirm)

    @game.command(name="close",description="Закрыть вход и сменить пароль закончившегося матча")
    async def close_game(i:discord.Interaction,match:str,confirm:bool=False):
        game_admin(i)
        require(confirm,"Подтверди закрытие входа параметром confirm:true.")
        await game_operation(i,match,"close")

    if game_control:
        admin.add_command(game)

    @admin.command(name="publish",description="Опубликовать составы или результаты в текущем канале без личных данных")
    async def publish(i:discord.Interaction,results:bool=False):
        organizer(i);s=event_db(i).read()
        if results:
            require(s.get("results"),"Утверждённых результатов пока нет.")
            msg="\n\n".join(f"**{match_label(s,k)}**\n"+"\n".join(f"{n}. {nick(s,u)}" for n,u in enumerate(v["order"],1)) for k,v in s["results"].items())
        else:
            require(s.get("groups"),"Жеребьёвки ещё нет.")
            msg=groups_text(s)
        # Do not truncate a full 32-player draw; Discord limits each message to 2,000 chars.
        chunks=[]
        for block in msg.split("\n\n"):
            if chunks and len(chunks[-1])+len(block)<1850: chunks[-1]+="\n\n"+block
            else:chunks.append(block)
        is_official=bool(public_file and getattr(i,"channel_id",None)==s.get("announcement_channel")
                         and s.get("announcement_channel") in public_channels)
        for n,ch in enumerate(chunks):
            mentions=discord.AllowedMentions.none()
            if n==0 and is_official:
                ch,mentions=tournament_ping(ch)
            await reply(i,ch,private=False,mentions=mentions)

    async def button_action(i, callback, *args):
        try:
            return await callback(i,*args)
        except app_commands.AppCommandError as e:
            await error(i,e)
        except RuleError as e:
            await reply(i,localized_error(i,e))
        except Exception as e:
            log.error("Discord panel action failed (%s)",type(e).__name__)
            await reply(i,"Не удалось выполнить действие. Попробуй команду или обратись к организатору.")

    class AnnouncementMapSelect(discord.ui.Select):
        def __init__(self,channel_id,state,editing):
            keep=stage_map(state)
            self.channel_id,self.snapshot,self.editing=channel_id,stage_snapshot(state),editing
            options=[discord.SelectOption(label=name,value=key,
                       description="Текущая карта" if key==keep else None) for key,name in MAP_NAMES.items()]
            options.append(discord.SelectOption(label="Без карты / No map",value="none"))
            super().__init__(placeholder="Карта этапа / Stage map", options=options)

        async def callback(self,i):
            async def show(j):
                organizer(j)
                current=event_db(j).read()
                require(stage_snapshot(current)==self.snapshot,"Этап изменился. Открой панель заново.")
                chosen=self.values[0]
                require(chosen=="none" or chosen in MAP_NAMES,"Карта не поддерживается в анонсах.")
                await j.response.send_modal(AnnouncementForm(self.channel_id,
                    existing=current if self.editing else None,map_name=chosen if chosen in MAP_NAMES else None))
            await button_action(i,in_stage,self.channel_id,show)

    async def choose_announcement_map(i,channel_id,state,editing=False):
        view=discord.ui.View(timeout=600)
        view.add_item(AnnouncementMapSelect(channel_id,state,editing))
        await i.response.send_message("Выбери карту для анонса. После выбора откроется форма.",view=view,ephemeral=True)

    class AnnouncementForm(discord.ui.Modal,title="Анонс этапа ARENA1 · EN / RU"):
        title_en=discord.ui.TextInput(label="EN · Stage title",max_length=80)
        description_en=discord.ui.TextInput(label="EN · Description",style=discord.TextStyle.paragraph,max_length=500)
        name_field=discord.ui.TextInput(label="RU · Название этапа",max_length=80)
        description_field=discord.ui.TextInput(label="RU · Описание",style=discord.TextStyle.paragraph,max_length=500)
        starts_field=discord.ui.TextInput(label="UTC · YYYY-MM-DD HH:MM",max_length=16)

        def __init__(self,channel_id,existing=None,map_name=None):
            super().__init__()
            self.channel_id,self.existing,self.map_name=channel_id,existing,map_name
            map_title=MAP_NAMES.get(map_name,"Без карты")
            self.title=f"{'Правка' if existing else 'Анонс'} ARENA1 · {map_title}"
            if existing:
                self.name_field.default=existing["title"]
                self.starts_field.default=datetime.fromtimestamp(existing["event_starts"],timezone.utc).strftime("%Y-%m-%d %H:%M")
                self.description_field.max_length=max(500,min(800,len(existing["description"])))
                self.description_field.default=existing["description"]
                self.title_en.default=existing.get("title_en") or None
                self.description_en.default=existing.get("description_en") or None

        async def on_submit(self,i):
            args=(self.name_field.value,self.starts_field.value,self.description_field.value,
                  self.title_en.value,self.description_en.value)
            if self.existing:
                await button_action(i,in_stage,self.channel_id,edit_event_announcement,self.existing["announcement_message"],*args,self.map_name)
            else:
                await button_action(i,in_stage,self.channel_id,publish_announcement,*args,self.map_name)

    class RegistrationForm(discord.ui.Modal,title="Регистрация ARENA1 FFA"):
        steam=discord.ui.TextInput(label="Ссылка Steam или SteamID64",max_length=150,
                                   placeholder="Ник подставится из Steam")

        def __init__(self,uid,english=False):
            super().__init__()
            if english:
                self.title="ARENA1 FFA Registration"
                self.steam.label="Steam profile link or SteamID64"
                self.steam.placeholder="Your nickname is imported from Steam"
            _,sid=db.player_profile(uid)
            self.steam.default=sid or None

        async def on_submit(self,i):
            await button_action(i,register.callback,self.steam.value)

    class MissingNicknameForm(discord.ui.Modal,title="Игровой ник для заявки"):
        nickname=discord.ui.TextInput(label="Игровой ник",max_length=32,required=True)

        def __init__(self,uid,sid,english=False):
            super().__init__()
            if english:
                self.title="Add your in-game nickname"
                self.nickname.label="In-game nickname"
            self.uid,self.sid=uid,sid

        async def on_submit(self,i):
            async def finish(j):
                require(member(j)==self.uid,"Эта форма для другого игрока.")
                await save_registration(j,self.sid,self.nickname.value)
            await button_action(i,finish)

    class MissingNicknameView(discord.ui.View):
        def __init__(self,uid,sid,english=False):
            super().__init__(timeout=300)
            self.uid,self.sid=uid,sid
            if english:
                self.children[0].label="Enter nickname"

        @discord.ui.button(label="Указать ник",style=discord.ButtonStyle.primary)
        async def set_missing_name(self,i,button):
            async def show(j):
                require(member(j)==self.uid,"Эта кнопка для другого игрока.")
                require(registration_open(event_db(j).read()),"Регистрация закрыта.")
                await j.response.send_modal(MissingNicknameForm(self.uid,self.sid,en(j)))
            await button_action(i,show)

    async def show_form(i,form,admin_only):
        if admin_only:
            organizer(i)
        else:
            member(i)
        await i.response.send_modal(form())

    class PlayerPanel(discord.ui.View):
        def __init__(self,bilingual=False):
            super().__init__(timeout=None)
            if bilingual:
                labels={"register":"Register / Записаться","checkin":"Check in / Подтвердить",
                        "schedule":"Schedule / Расписание","participants":"Players / Участники"}
                for item in self.children:
                    item.label=labels[item.custom_id.rsplit(":",1)[-1]]

        def link_public_stage(self,s,bilingual=False):
            if not (public_file and s.get("announcement_channel") in public_channels
                    and (s.get("public_slug") or s.get("announcement_message"))):
                return self
            url=f"{SITE_URL}?stage={public_slug(s)}"
            for item in list(self.children):
                key=(item.custom_id or "").rsplit(":",1)[-1]
                if key not in ("participants","schedule"):
                    continue
                self.remove_item(item)
                label="Groups & schedule / Группы и расписание" if key=="schedule" and bilingual else item.label
                section="players" if key=="participants" else "schedule"
                self.add_item(discord.ui.Button(label=label,style=discord.ButtonStyle.link,
                                                url=f"{url}#{section}",row=item.row))
            return self

        @discord.ui.button(label="Записаться",style=discord.ButtonStyle.primary,custom_id="arena1:ffa:v1:register")
        async def registration(self,i,button):
            await button_action(i,register.callback)

        @discord.ui.button(label="Подтвердить участие",style=discord.ButtonStyle.success,custom_id="arena1:ffa:v1:checkin")
        async def attendance(self,i,button):
            await button_action(i,checkin.callback)

        @discord.ui.button(label="Группы и расписание",style=discord.ButtonStyle.secondary,custom_id="arena1:ffa:v1:schedule")
        async def schedule(self,i,button):
            await button_action(i,show_schedule)

        @discord.ui.button(label="Участники",style=discord.ButtonStyle.secondary,custom_id="arena1:ffa:v1:participants",row=1)
        async def roster(self,i,button):
            await button_action(i,participants.callback)

    def checkin_expired(state):
        return state.get("phase")=="checkin" and time.time()>=state["checkin_until"]

    def checkin_schedule_text(state, *, bilingual=False, english=False):
        window=stage_checkin_times(state,scheduled=state.get("announcement_channel") in public_channels)
        if not window:
            return ""
        opens,until=window
        if opens is None:
            label="Check-in closes / Подтверждение до" if bilingual else ("Check-in closes" if english else "Подтверждение до")
            return f"**{label}:** <t:{until}:F>"
        label="Check-in / Подтверждение участия" if bilingual else ("Check-in" if english else "Подтверждение участия")
        return f"**{label}:** <t:{opens}:F> → <t:{until}:F>"

    def announcement_content(s):
        name=discord.utils.escape_markdown(s["title"])
        description=s["description"]
        phase=s["phase"]
        status={
            "registration":("Registration is open.","Регистрация открыта."),
            "checkin":("Registration and check-in are open.","Регистрация и подтверждение участия открыты."),
            "groups":("Groups and schedule are published.","Жеребьёвка завершена."),
            "final":("See the final roster and start time in Schedule.","Смотри состав и время финала в расписании."),
            "done":("The event is complete.","Этап завершён."),
            "cancelled":("This stage was cancelled.","Этап отменён."),
        }[phase]
        if checkin_expired(s):
            status=("Registration and check-in are closed. Waiting for the draw.","Регистрация и подтверждение участия закрыты. Ждём жеребьёвку.")
        if s.get("title_en") and s.get("description_en"):
            english=discord.utils.escape_markdown(s["title_en"])
            text=f"**EN · {english}**\n{s['description_en']}\n\n**RU · {name}**\n{description}\n\n{status[0]} / {status[1]}"
        else:
            text=f"**{name}**\n{description}\n\n{status[1]}"
        text+=f"\n**Starts / Начало:** <t:{s['event_starts']}:F>"
        if checkin_line:=checkin_schedule_text(s,bilingual=True):
            text+="\n"+checkin_line
        if name:=MAP_NAMES.get(stage_map(s)):
            text+=f"\n**Map / Карта:** {name}"
        if public_file and s["announcement_channel"] in public_channels:
            text+=f"\n\n[Players & schedule / Участники и расписание]({SITE_URL}?stage={public_slug(s)})"
            if registration_open(s):
                text+="\nIn-game nicknames are public. / Игровые ники видны на сайте."
        return text

    def announcement_embed(s, channel):
        screenshot=MAP_SCREENSHOTS.get(stage_map(s))
        if not screenshot:
            return None
        guild=getattr(channel,"guild",None)
        me=getattr(guild,"me",None)
        if me is not None and callable(getattr(channel,"permissions_for",None)) and not channel.permissions_for(me).embed_links:
            return None
        return discord.Embed().set_image(url=screenshot)

    def announcement_view(s):
        phase=s["phase"]
        if phase in ("done","cancelled"):
            return None
        view=PlayerPanel(bilingual=True)
        visible={"schedule","participants"}
        if registration_open(s):
            visible.add("register")
        if phase=="checkin" and not checkin_expired(s):
            visible.add("checkin")
        for item in list(view.children):
            if item.custom_id.rsplit(":",1)[-1] not in visible:
                view.remove_item(item)
        return view.link_public_stage(s,bilingual=True)

    async def publish_announcement(i,title,starts_utc,description,title_en,description_en,map_name):
        organizer(i)
        channel=i.channel
        destination=event_channel(i)
        starts=utc_text(starts_utc.strip())
        await i.response.defer(ephemeral=True)
        if destination and getattr(channel,"id",None)!=destination:
            try:
                channel=client.get_channel(destination) or await client.fetch_channel(destination)
            except discord.HTTPException:
                channel=None
        require(channel is not None and callable(getattr(channel,"send",None)),
                "Не удалось открыть выбранный текстовый канал для анонса.")
        async with announcement_lock:
            stage=event_db(i)
            s=stage.prepare_announcement(title,starts,description,channel.id,title_en=title_en,description_en=description_en,map_name=map_name)
            try:
                content=announcement_content(s)
                mentions=discord.AllowedMentions.none()
                if public_file and channel.id in public_channels:
                    content,mentions=tournament_ping(content)
                post=await channel.send(content,view=announcement_view(s),embed=announcement_embed(s,channel),
                                        allowed_mentions=mentions)
            except (discord.Forbidden,discord.NotFound):
                await reply(i,"Анонс не отправлен: у бота нет доступа к каналу. Проверь права, затем повтори /ffa-admin open здесь.");return
            except discord.HTTPException:
                await reply(i,"Discord не подтвердил отправку. Проверь канал перед повтором /ffa-admin open.");return
            stage.save_announcement(channel.id,post.id)
            if autonomous and channel.id==game_channel:
                stage.enable_autonomous(post.id)
        await reply(i,f"Анонс опубликован: {post.jump_url}. Регистрация открыта.")

    async def edit_event_announcement(i,message,title,starts_utc,description,title_en,description_en,map_name):
        organizer(i)
        stage=event_db(i)
        starts=utc_text(starts_utc.strip())
        await i.response.defer(ephemeral=True)
        stage.edit_announcement(message,title,starts,description,title_en=title_en,description_en=description_en,map_name=map_name)
        warning=await refresh_announcement(stage)
        await reply(i,warning or "Анонс обновлён в том же сообщении. Заявки сохранены.")

    async def refresh_announcement(stage,allow_missing=False):
        async with announcement_lock:
            s=stage.read()
            if not s.get("announcement_message"):
                return None
            try:
                channel=client.get_channel(s["announcement_channel"])
                if channel is None:
                    channel=await client.fetch_channel(s["announcement_channel"])
                post=channel.get_partial_message(s["announcement_message"])
                await post.edit(content=announcement_content(s),view=announcement_view(s),embed=announcement_embed(s,channel),
                                allowed_mentions=discord.AllowedMentions.none())
            except discord.NotFound as e:
                if allow_missing and e.code==10008:
                    return None
                return "Анонс не найден. Проверь канал и старый пост."
            except (discord.HTTPException,AttributeError):
                return "Анонс не обновился. Проверь канал и попробуй /ffa-admin announce-refresh."
            return None

    async def show_schedule(i):
        uid=member(i)
        s=event_db(i).read()
        if not s.get("groups"):
            text=local(i,"Расписание появится после жеребьёвки.","The schedule will be available after the draw.")
            if checkin_line:=checkin_schedule_text(s,english=en(i)):
                text+="\n"+checkin_line
            await reply(i,text)
            return
        lines=[local(i,"**ARENA1 FFA · Группы и расписание**","**ARENA1 FFA · Groups and schedule**")]
        own=[match_label(s,k,en(i)) for k,players in s["groups"].items() if uid in players]
        if own:
            lines.append(local(i,"**Твои матчи:** ","**Your matches:** ")+" · ".join(own))
        for match in sorted(s["groups"],key=lambda k:(k=="FINAL",k)):
            roster=s["groups"][match]
            names=", ".join(nick(s,u) for u in roster)
            lines.append(f"**{match_label(s,match,en(i))}** ({len(roster)}): {names}")
        if "FINAL" not in s["groups"]:
            lines.append(local(i,"Финал: состав после завершения групповых матчей.","The final roster is set after all group matches."))
        # Keep one private response per group if names do not fit in one response.
        chunk=""
        for line in lines:
            if chunk and len(chunk)+1+len(line)>1850:
                await reply(i,chunk)
                chunk=""
            chunk+=("\n" if chunk else "")+line
        if chunk:
            await reply(i,chunk)

    phase_labels={
        "registration":"регистрация открыта","checkin":"check-in","groups":"группы",
        "final":"финал","done":"завершён","cancelled":"отменён",
    }

    def panel_channels(current):
        ids=list(channel_databases)
        primary=db.read().get("announcement_channel")
        for cid in (primary,current):
            if cid and cid not in ids:
                ids.append(cid)
        return ids[:25]

    def stage_snapshot(state):
        return tuple(state.get(k) for k in ("announcement_message","event_starts","phase","title"))

    def organizer_panel_text(i,channel_id):
        state=channel_databases.get(channel_id,db).read()
        channel=f"<#{channel_id}>" if channel_id else "этот канал"
        lines=[f"**Управление этапом · {channel}**"]
        if state:
            lines.append(f"**{discord.utils.escape_markdown(state['title'])}** · {phase_labels[state['phase']]}")
            if state.get("event_starts"):
                lines.append(f"Начало: <t:{state['event_starts']}:F>")
            if checkin_line:=checkin_schedule_text(state):
                lines.append(checkin_line)
            if checkin_expired(state):
                lines.append("Check-in завершён. Можно провести жеребьёвку.")
            players=state["players"].values()
            lines.append(f"Заявок: {len(state['players'])} · check-in: {sum(p['checked'] for p in players)}")
            if state.get("announcement_message"):
                lines.append(f"[Открыть анонс](https://discord.com/channels/{i.guild_id}/{state['announcement_channel']}/{state['announcement_message']})")
        else:
            lines.append("Активного этапа нет. Нажми «Создать анонс».")
        return "\n".join(lines)

    class StageSelect(discord.ui.Select):
        def __init__(self,current,channels):
            options=[]
            for cid in channels:
                state=channel_databases.get(cid,db).read()
                channel=client.get_channel(cid)
                label=state.get("title") or (f"#{channel.name}" if channel else f"Канал {cid}")
                options.append(discord.SelectOption(label=label[:100],value=str(cid),default=cid==current,
                                                     description=phase_labels.get(state.get("phase"),"Нет активного этапа")))
            super().__init__(placeholder="Выбрать этап",options=options,row=0)

        async def callback(self,i):
            await button_action(i,self.change)

        async def change(self,i):
            organizer(i)
            channel_id=int(self.values[0])
            require(channel_id in self.view.channels,"Этот этап больше не доступен.")
            await i.response.edit_message(content=organizer_panel_text(i,channel_id),
                                          view=OrganizerPanel(channel_id,self.view.channels))

    class StageConfirm(discord.ui.View):
        def __init__(self,channel_id,snapshot,action):
            super().__init__(timeout=180)
            self.channel_id,self.snapshot,self.action=channel_id,snapshot,action

        @discord.ui.button(label="Подтвердить",style=discord.ButtonStyle.danger)
        async def confirm(self,i,button):
            async def finish(j):
                organizer(j)
                require(stage_snapshot(event_db(j).read())==self.snapshot,"Этап изменился. Открой панель заново.")
                await self.action(j,True)
            await button_action(i,in_stage,self.channel_id,finish)

    class ScheduleForm(discord.ui.Modal,title="Назначить время матча"):
        match=discord.ui.TextInput(label="Код группы или FINAL",max_length=5)
        when=discord.ui.TextInput(label="Начало игры UTC: YYYY-MM-DD HH:MM",max_length=16)

        def __init__(self,channel_id):
            super().__init__()
            self.channel_id=channel_id

        async def on_submit(self,i):
            await button_action(i,in_stage,self.channel_id,schedule.callback,self.match.value,self.when.value)

    class OrganizerPanel(discord.ui.View):
        def __init__(self,channel_id,channels):
            super().__init__(timeout=900)
            self.channel_id,self.channels=channel_id,channels
            stage=channel_databases.get(channel_id,db).read()
            phase=stage.get("phase")
            self.snapshot=stage_snapshot(stage)
            if not game_control or channel_id!=game_channel:
                self.remove_item(self.game_tools)
            has_post=bool(stage.get("announcement_message"))
            self.create.disabled=has_post or phase not in (None,"registration")
            self.edit.disabled=not has_post or phase not in ("registration","checkin")
            self.refresh.disabled=not has_post
            self.attendance.disabled=phase!="registration"
            self.seeding.disabled=not checkin_expired(stage)
            self.timing.disabled=phase not in ("groups","final")
            self.prepare_access.disabled=not has_post or channel_id in test_channels or phase not in ("registration","checkin","groups","final")
            self.stop_stage.disabled=phase not in ("registration","checkin","groups","final")
            self.archive_stage.disabled=phase not in ("done","cancelled")
            if channels:
                self.add_item(StageSelect(channel_id,channels))

        async def operate(self,i,callback,*args):
            async def run(j):
                organizer(j)
                require(stage_snapshot(event_db(j).read())==self.snapshot,"Этап изменился. Открой панель заново.")
                await callback(j,*args)
            await button_action(i,in_stage,self.channel_id,run)

        @discord.ui.button(label="Создать анонс",style=discord.ButtonStyle.primary,row=1)
        async def create(self,i,button):
            await self.operate(i,open_event.callback)

        @discord.ui.button(label="Править анонс",style=discord.ButtonStyle.secondary,row=1)
        async def edit(self,i,button):
            async def form(j):
                state=event_db(j).read()
                require(state.get("phase") in ("registration","checkin") and state.get("announcement_message"),
                        "Нет анонса, который можно редактировать на этом этапе.")
                await choose_announcement_map(j,self.channel_id,state,editing=True)
            await self.operate(i,form)

        @discord.ui.button(label="Обновить пост",style=discord.ButtonStyle.secondary,row=1)
        async def refresh(self,i,button):
            await self.operate(i,refresh_event_announcement.callback)

        @discord.ui.button(label="Заявки",style=discord.ButtonStyle.secondary,row=1)
        async def applications(self,i,button):
            await self.operate(i,entrants.callback)

        @discord.ui.button(label="Открыть check-in",style=discord.ButtonStyle.primary,row=2)
        async def attendance(self,i,button):
            await self.operate(i,start_checkin.callback)

        @discord.ui.button(label="Провести жеребьёвку",style=discord.ButtonStyle.primary,row=2)
        async def seeding(self,i,button):
            await self.operate(i,draw.callback)

        @discord.ui.button(label="Назначить матч",style=discord.ButtonStyle.secondary,row=2)
        async def timing(self,i,button):
            await self.operate(i,show_form,lambda:ScheduleForm(self.channel_id),True)

        @discord.ui.button(label="Управление Quake",style=discord.ButtonStyle.secondary,row=4)
        async def game_tools(self,i,button):
            async def show(j):
                game_admin(j)
                state=event_db(j).read()
                options=[discord.SelectOption(label=k,value=k) for k in state.get("groups",{})
                         if k not in state.get("results",{})]
                require(options,"Нет назначенных незавершённых матчей.")
                class Games(discord.ui.View):
                    @discord.ui.select(placeholder="Состояние назначенного матча",options=options,max_values=1)
                    async def game_status(self,k,select):
                        await button_action(k,in_stage,game_channel,game_operation,select.values[0],"status")
                await j.response.send_message("Выбери матч для проверки состояния. "
                    "Действия с подтверждением: /ffa-admin game prepare, ready, result, close.",
                    view=Games(timeout=180),ephemeral=True)
            await self.operate(i,show)

        @discord.ui.button(label="Сервер и пароль этапа",style=discord.ButtonStyle.secondary,row=4)
        async def prepare_access(self,i,button):
            await self.operate(i,prepare_stage_access.callback)

        async def ask_to_confirm(self,i,operation,action):
            async def ask(j):
                state=event_db(j).read()
                require(state,"Нет этапа.")
                title=discord.utils.escape_markdown(state["title"])
                channel=f" в <#{self.channel_id}>" if self.channel_id else ""
                await j.response.send_message(f"{operation} этап **{title}**{channel}? Данные не удалятся.",
                    view=StageConfirm(self.channel_id,self.snapshot,action),ephemeral=True)
            await self.operate(i,ask)

        @discord.ui.button(label="Отменить этап",style=discord.ButtonStyle.danger,row=3)
        async def stop_stage(self,i,button):
            await self.ask_to_confirm(i,"Отменить",cancel_event.callback)

        @discord.ui.button(label="В архив",style=discord.ButtonStyle.secondary,row=3)
        async def archive_stage(self,i,button):
            await self.ask_to_confirm(i,"Архивировать",archive_event.callback)

        @discord.ui.button(label="Открыть архив",style=discord.ButtonStyle.secondary,row=3)
        async def archived(self,i,button):
            await self.operate(i,archived_events.callback)

    @player.command(name="panel",description="Кнопки игрока. public — публикация организатором в этом канале")
    async def player_panel(i:discord.Interaction,public:bool=False):
        member(i)
        if public:
            organizer(i)
        await i.response.send_message(
            "**ARENA1 FFA · Панель игрока**\n"
            "Заявка не гарантирует место. Подтверждение участия откроется отдельно.",
            view=PlayerPanel().link_public_stage(event_db(i).read()),ephemeral=not public,
        )

    @admin.command(name="panel",description="Открыть приватную панель организатора")
    async def admin_panel(i:discord.Interaction):
        organizer(i)
        current=event_channel(i)
        channels=panel_channels(current)
        selected=current or (channels[0] if channels else None)
        await i.response.send_message(organizer_panel_text(i,selected),
                                      view=OrganizerPanel(selected,channels),ephemeral=True)

    @tree.error
    async def error(i, err):
        cause=getattr(err,"original",err)
        if isinstance(cause,RuleError):
            await reply(i,localized_error(i,cause))
        else:
            log.error("Discord command failed (%s)",type(cause).__name__)
            await reply(i,"Не удалось выполнить команду. Проверь журнал процесса, не отправляй токены или пароли.")

    tree.add_command(player,guild=guild)
    tree.add_command(admin,guild=guild)

    class AutoHooks:
        def __init__(self,stage):
            self.stage=stage
            self.channel=None

        async def public_channel(self):
            return client.get_channel(game_channel) or await client.fetch_channel(game_channel)

        async def ensure_channel(self,s):
            public=await self.public_channel()
            g=public.guild
            marker=f"arena1-stage:{s['announcement_message']}"
            found=[c for c in g.text_channels if c.topic==marker]
            if len(found)>1:
                raise RuleError("Несколько одинаковых закрытых каналов.")
            existing=found[0] if found else None
            members=[str(uid) for uid,p in s["players"].items() if p["checked"]]
            # Discord has a finite permission-overwrite limit. Fail closed
            # rather than accidentally expose the participant channel.
            require(len(members)<=90,"Слишком много подтверждённых участников для закрытого канала.")
            me=g.me
            require(me is not None,"Не удалось проверить права бота.")
            perms={g.default_role:discord.PermissionOverwrite(view_channel=False),
                   me:discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True,manage_channels=True)}
            if organizer_role and (role:=g.get_role(organizer_role)):
                perms[role]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
            for uid in members:
                member_obj=g.get_member(int(uid)) or (next((obj for obj in existing.overwrites if getattr(obj,"id",None)==int(uid)),None) if existing else None) or await g.fetch_member(int(uid))
                perms[member_obj]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
            if existing is None:
                existing=await g.create_text_channel(f"ffa-{s['announcement_message']}",topic=marker,
                   overwrites=perms,reason="ARENA1 tournament checked-in players")
            elif existing.overwrites != perms and s["phase"]!="done":
                await existing.edit(overwrites=perms,reason="ARENA1 tournament participant permissions")
            require(existing.overwrites.get(g.default_role) is not None and existing.overwrites[g.default_role].view_channel is False,
                    "Не удалось подтвердить приватность канала.")
            self.channel=existing
            if s.get("automation",{}).get("channel")!=existing.id:
                self.stage.auto_set(s["announcement_message"],channel=existing.id)

        async def post(self,s,key,channel,text,ping=False):
            if not self.stage.auto_claim(s["announcement_message"],key):
                return
            if ping:
                text,mentions=tournament_ping(text)
            else:
                mentions=discord.AllowedMentions.none()
            try:
                await channel.send(text,allowed_mentions=mentions)
            except Exception as error:
                log.warning("Tournament publication not confirmed (%s): %s",key,type(error).__name__)

        async def draw(self,s):
            ids=[p["steam"] for p in sorted(s["players"].values(),key=lambda p:p["priority"]) if p["checked"]][:s["cap"]]
            try:
                items=await asyncio.to_thread(qlstats,ids) if len(ids)>8 else []
                ratings={v["id"]:v["elo"] for v in items if v["games"]>=5}
            except Exception:
                ratings={}
            await asyncio.to_thread(self.stage.draw,ratings=ratings)
            await refresh_announcement(self.stage)

        async def publish_draw(self,s):
            msg=groups_text(s)
            # Max 32 names; split into match blocks as in the manual publisher.
            blocks=msg.split("\n\n")
            if self.channel:
                await self.post(s,"private-welcome",self.channel,
                    "ARENA1 FFA · confirmed players / участники с check-in. "
                    "Пароль каждого матча отправляется лично только его составу. "
                    "Если личные сообщения закрыты, используй /ffa connect в канале анонса: "
                    f"<#{game_channel}>. Не показывай пароль на стриме.")
            for n,block in enumerate(blocks):
                await self.post(s,f"draw-public-{n}",await self.public_channel(),block,ping=n==0)
                await self.post(s,f"draw-private-{n}",self.channel,block)
            if s["phase"]=="final" and len(s["groups"])>1:
                line=f"**FINAL / Финал** · <t:{s['schedule']['FINAL']}:F>\n"+", ".join(nick(s,u) for u in s["groups"]["FINAL"])
                await self.post(s,"final-roster-public",await self.public_channel(),line,ping=True)
                await self.post(s,"final-roster-private",self.channel,line)

        async def request(self,s,match,op):
            if op=="access":
                cached=access.get((str(self.stage.filename),match))
                if cached:
                    return {"password":cached[1]}
            return await game_control.request(controlled_binding(self.stage,s,match,op))

        async def deliver(self,s,match,response):
            # Password kept out of the public and shared private stage channel.
            key=str(self.stage.filename),match
            credentials=(game_control.address,response["password"])
            access[key]=credentials
            closed_access.discard(key)
            for uid in s["groups"][match]:
                fresh=self.stage.read()
                if fresh.get("announcement_message")!=s["announcement_message"] or uid not in fresh["groups"].get(match,[]) or match in fresh["results"]:
                    return
                if not self.stage.claim_match_dm(s["announcement_message"],match,uid):
                    continue
                try:
                    recipient=client.get_user(int(uid)) or await client.fetch_user(int(uid))
                    await recipient.send(dm_match_text(fresh,match,credentials),allowed_mentions=discord.AllowedMentions.none())
                except (discord.HTTPException,asyncio.TimeoutError,OSError):
                    log.warning("A player could not receive a match DM; /ffa connect remains available")
            await self.post(s,match+"-join",self.channel,
                f"**{match}** · вход открыт / join now. "
                f"Состав: {', '.join(nick(s,u) for u in s['groups'][match])}. "
                f"Матч: <t:{s['schedule'][match]}:t>. Проверь личные сообщения или /ffa connect в <#{game_channel}>.")

        async def close_access(self,s,match):
            key=str(self.stage.filename),match
            access.pop(key,None)
            closed_access.add(key)

        async def publish_result(self,s,match,result):
            scores=result.get("scores",{})
            lines=[f"**ARENA1 FFA · {match} — Results / Результаты**"]
            for n,uid in enumerate(result["order"],1):
                line=f"{n}. {nick(s,uid)}"
                if uid in scores:
                    line+=f" — {scores[uid]}"
                lines.append(line)
            if match=="FINAL":
                lines.append(f"**Winner / Победитель: {nick(s,result['order'][0])}**")
            msg="\n".join(lines)
            await self.post(s,match+"-result-public",await self.public_channel(),msg,ping=match=="FINAL")
            await self.post(s,match+"-result-private",self.channel,msg)

        async def schedule_changed(self,s,match):
            await self.post(s,f"{match}-schedule-{s['schedule'][match]}",self.channel,
                f"Расписание обновлено / Schedule updated: {match} <t:{s['schedule'][match]}:F>.")
            await refresh_announcement(self.stage)

        async def refresh(self,s):
            await refresh_announcement(self.stage)

        async def review(self,s,key,text):
            # Operational exceptions must not publish misleading results.
            if not self.stage.auto_claim(s["announcement_message"],"review-"+key):
                return
            try:
                public=await self.public_channel()
                owner=public.guild.owner_id
                recipient=client.get_user(owner) or await client.fetch_user(owner)
                await recipient.send("ARENA1 FFA · "+text,allowed_mentions=discord.AllowedMentions.none())
            except Exception:
                log.warning("Tournament review needs organizer: %s",key)

        async def archive(self,s):
            if not s.get("automation",{}).get("channel") or s.get("automation",{}).get("archived"):
                return
            public=await self.public_channel()
            ch=public.guild.get_channel(s["automation"]["channel"])
            if ch is None:
                return
            require(ch.topic==f"arena1-stage:{s['announcement_message']}","Канал архивирования не совпадает.")
            # Preserve chat history but remove participant write access.
            new=dict(ch.overwrites)
            for target,perm in new.items():
                if isinstance(target,discord.Member) and target.id!=public.guild.me.id:
                    perm.send_messages=False
            await ch.edit(name=f"archive-{s['announcement_message']}",overwrites=new,reason="ARENA1 tournament finished")
            self.stage.auto_set(s["announcement_message"],archived=True)

    @tasks.loop(seconds=15)
    async def sync_autonomous_tournament():
        stage=public_stages[game_channel]
        hooks=AutoHooks(stage)
        try:
            async with game_lock:
                state=stage.read()
                if state.get("autonomous") and state.get("phase") in ("registration","checkin"):
                    policy=state.get("event_starts")
                    if state.get("automation",{}).get("cutoff_synced")!=policy:
                        if not await refresh_announcement(stage):
                            stage.auto_set(state["announcement_message"],cutoff_synced=policy)
                await advance(stage,hooks)
        except (GameControlError,RuleError,discord.HTTPException,OSError,asyncio.TimeoutError) as error:
            log.warning("Tournament automation waiting: %s",getattr(error,"code",type(error).__name__))
            state=stage.read()
            if state.get("autonomous") and state.get("announcement_message") and state.get("phase") in ("groups","final"):
                await hooks.review(state,"blocked-"+getattr(error,"code",type(error).__name__),
                    "Automation paused / Автоматизация ожидает проверки: "+getattr(error,"code",type(error).__name__))
        except Exception as error:
            log.warning("Tournament automation failed (%s)",type(error).__name__)

    @sync_autonomous_tournament.before_loop
    async def wait_before_autonomous():
        await client.wait_until_ready()
        loaded=client.get_guild(guild_id)
        if loaded and loaded.me:
            log.warning("Autonomous private-channel permission: %s",loaded.me.guild_permissions.manage_channels)

    @tasks.loop(minutes=10)
    async def sync_steam_names():
        for uid,sid in db.profiles_due(int(time.time())-6*3600):
            try:
                _,name=await lookup_steam_profile(sid)
                db.sync_steam_nickname(uid,sid,name)
            except Exception as e:
                log.warning("Steam profile synchronization failed (%s)",type(e).__name__)
                db.sync_steam_nickname(uid,sid,None)
            await asyncio.sleep(1)

    @sync_steam_names.before_loop
    async def wait_before_steam_sync():
        await client.wait_until_ready()

    @tasks.loop(seconds=30)
    async def sync_public_website():
        try:
            await asyncio.to_thread(write_public_feed,public_file,guild_id,public_stages)
        except Exception as e:
            log.warning("Website feed synchronization failed (%s)",type(e).__name__)

    @sync_public_website.before_loop
    async def wait_before_website_sync():
        await client.wait_until_ready()

    closed_posts={}
    @tasks.loop(seconds=15)
    async def sync_closed_checkins():
        for stage in [db,*channel_databases.values()]:
            state=stage.read()
            channel=state.get("announcement_channel")
            message=state.get("announcement_message")
            if not checkin_expired(state) or not channel or not message:
                closed_posts.pop(stage.filename,None)
                continue
            key=(channel,message,state["checkin_until"])
            if closed_posts.get(stage.filename)==key:
                continue
            try:
                warning=await refresh_announcement(stage)
                if not warning:
                    closed_posts[stage.filename]=key
                else:
                    log.warning("Closed check-in announcement could not be refreshed")
            except Exception as e:
                log.warning("Closed check-in refresh failed (%s)",type(e).__name__)

    @sync_closed_checkins.before_loop
    async def wait_before_checkin_sync():
        await client.wait_until_ready()

    @tasks.loop(seconds=15)
    async def sync_morning_checkins():
        await sync_morning_checkins_once(client,guild_id,public_stages,refresh_announcement)

    @sync_morning_checkins.before_loop
    async def wait_before_morning_checkin_sync():
        await client.wait_until_ready()

    async def setup_hook():
        client.add_view(PlayerPanel())
        await tree.sync(guild=guild)
        sync_steam_names.start()
        sync_closed_checkins.start()
        if autonomous:
            log.info("Autonomous tournament enabled for configured public stage")
            # Set the check-in policy before sync_morning_checkins can open it.
            stage=public_stages[game_channel]
            stage.enable_autonomous(stage.read().get("announcement_message"))
            sync_autonomous_tournament.start()
        if public_stages:
            sync_morning_checkins.start()
        if public_file and public_stages:
            sync_public_website.start()
    client.setup_hook=setup_hook
    return client,tree,guild

def main():
    token=os.environ.get("DISCORD_TOKEN")
    guild=os.environ.get("DISCORD_GUILD_ID")
    if not token or not guild:
        raise SystemExit("Настрой DISCORD_TOKEN и DISCORD_GUILD_ID. Токен не передавай в чат.")
    os.umask(0o077)
    path=Path(os.getenv("ARENA1_DB","data/arena1.sqlite3"))
    path.parent.mkdir(parents=True,exist_ok=True)
    profiles=os.getenv("ARENA1_PROFILE_DB")
    if profiles:
        Path(profiles).parent.mkdir(parents=True,exist_ok=True)
    primary=Tournament(path,profiles)
    test_channels={int(raw.strip()) for raw in os.getenv("ARENA1_TEST_CHANNELS","").split(",") if raw.strip()}
    channels={}
    for raw in os.getenv("ARENA1_STAGE_CHANNELS","").split(","):
        raw=raw.strip()
        if raw:
            channel_id=int(raw)
            channel_profiles=(path.with_name(f"test-profiles-{channel_id}.sqlite3") if channel_id in test_channels
                              else primary.profiles)
            channels[channel_id]=Tournament(path.with_name(f"stage-{channel_id}.sqlite3"),channel_profiles)
    public_file=os.getenv("ARENA1_PUBLIC_FEED_PATH")
    public_channels={int(raw.strip()) for raw in os.getenv("ARENA1_PUBLIC_CHANNELS","").split(",") if raw.strip()}
    control_vars=[os.environ.get(k,"").strip() for k in ("ARENA1_GAME_SOCKET","ARENA1_GAME_ADDRESS","ARENA1_GAME_CHANNEL")]
    require(all(control_vars) or not any(control_vars),"Нужно задать все параметры ARENA1_GAME_* или ни одного.")
    game_control=UnixGameControl(*control_vars[:2]) if all(control_vars) else None
    game_channel=int(control_vars[2]) if game_control else None
    bot,_,_=make_bot(int(guild),int(os.getenv("DISCORD_ORGANIZER_ROLE_ID") or "0"),primary,channels,public_file,public_channels,test_channels,
                      game_control=game_control,game_channel=game_channel,
                      autonomous=os.getenv("ARENA1_AUTONOMOUS_TOURNAMENT")=="1")
    bot.run(token)

if __name__=="__main__":
    main()
