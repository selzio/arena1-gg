import { useEffect } from "react";
import { useLang } from "../hooks/useLang";
import "./ffa-home.css";

const communityDiscord = "https://discord.gg/fGrjNUSkx";

const copy = {
  ru: {
    title: "ARENA1 FFA · Чемпионат по Quake Live",
    eyebrow: "Чемпионат по Quake Live · Free For All",
    lead: "ARENA1 FFA пройдёт на Almost Lost. Чемпионат по Quake Live в режиме Free For All: до 32 игроков, групповой этап и финал. Хочешь сыграть, стримить или смотреть? Присоединяйся к ARENA1 в Discord уже сейчас.",
    gameLink: "Quake Live в Steam",
    status: "Дату и старт регистрации объявим в Discord.",
    discord: "В Discord",
    shotCredit: "Almost Lost · Кадр карты из Quake Live",
    stats: "Параметры матча",
    metrics: [["Карта", "Almost Lost"], ["Участники", "До 32"], ["Фраглимит", "55 фрагов"], ["Таймлимит", "15 минут"]],
    rules: "Как играем",
    ruleItems: ["Режим Free For All: каждый играет за себя.", "При 32 участниках играют четыре группы по восемь. Двое лучших из каждой группы выходят в финал на восемь игроков.", "Если участников меньше, групп будет меньше, а мест в финале на группу — больше. Точную схему объявим после закрытия записи, до начала игр.", "Матч стартует, когда все активные игроки нажмут Ready.", "Матч заканчивается, когда кто-то набирает 55 фрагов или проходит 15 минут.", "Ещё 8 мест зарезервированы для наблюдателей и стримеров. Это не игровые слоты."],
    draw: "Как проходит жеребьёвка",
    drawItems: ["После закрытия check-in делим подтвердившихся игроков на рейтинговые группы по близкому FFA-рейтингу в QLStats. Рейтинг нужен только для посева, а не для допуска к турниру.","Если у всех 32 участников есть рейтинг, получится восемь рейтинговых групп по четыре игрока. Из каждой случайно распределяем по одному игроку в каждую из четырёх игровых групп.","Игроков без FFA-рейтинга распределяем по группам по возможности поровну. Сохраняем код жеребьёвки, чтобы с тем же списком и рейтингами можно было повторить результат."],
    join: "Как участвовать",
    steps: ["Когда откроется запись, укажи, хочешь ли сыграть или стримить, и оставь свой контакт в Steam.", "Подтверждённых участников пригласим в закрытый канал чемпионата в Discord.", "В канале будут время, адрес сервера и пароль к матчу. Пароль на сайте не публикуется."],
    footerTagline: "Независимый чемпионат сообщества Quake Live.",
    footerTournament: "Турнир",
    footerRules: "Правила",
    footerJoin: "Как участвовать",
    footerContact: "Связь и партнёрство",
    footerCommunity: "Общий Discord",
    tools: "Инструменты ARENA1",
    toolNames: ["Демовьюер", "Respawn Lab", "Тренажёр таймингов"],
  },
  en: {
    title: "ARENA1 FFA · Quake Live Championship",
    eyebrow: "Quake Live · Free For All Championship",
    lead: "ARENA1 FFA will take place on Almost Lost. The Quake Live Free For All championship will feature up to 32 players, a group stage and a final. Want to play, stream or watch? Join the ARENA1 Discord now.",
    gameLink: "Quake Live on Steam",
    status: "We’ll announce the date and registration opening on Discord.",
    discord: "Join Discord",
    shotCredit: "Almost Lost · Quake Live map screenshot",
    stats: "Match settings",
    metrics: [["Map", "Almost Lost"], ["Players", "Up to 32"], ["Frag limit", "55 frags"], ["Time limit", "15 minutes"]],
    rules: "Match rules",
    ruleItems: ["Free For All: every player for themselves.", "With 32 players, we run four groups of eight. The top two in each group advance to the eight-player final.", "A smaller field means fewer groups and more final slots per group. We’ll announce the exact format after sign-ups close and before matches begin.", "The match starts when all active players mark themselves Ready.", "The match ends when a player reaches 55 frags or 15 minutes have elapsed, whichever comes first.", "Eight more slots are reserved for spectators and streamers. These are not playing slots."],
    draw: "How the group draw works",
    drawItems: ["Once check-in closes, we split confirmed players into seeding groups of similar QLStats FFA rating. Ratings are used for seeding only, not to decide who can enter.","With 32 rated players, we make eight seeding groups of four. From each, we randomly draw one player into each of the four match groups.","Players without an FFA rating are spread as evenly as possible across the groups. We save the draw seed so the same roster and ratings reproduce the result."],
    join: "How to take part",
    steps: ["When sign-ups open, tell us whether you want to play or stream and leave your Steam contact.", "Confirmed participants will be invited to the championship’s private Discord channel.", "The match time, server address and password will be posted in that channel. The password won't be published on this site."],
    footerTagline: "An independent Quake Live community championship.",
    footerTournament: "Tournament",
    footerRules: "Rules",
    footerJoin: "How to take part",
    footerContact: "Contact and partnerships",
    footerCommunity: "Community Discord",
    tools: "ARENA1 tools",
    toolNames: ["Demo Viewer", "Respawn Lab", "Timing Trainer"],
  },
};
const toolPaths = ["/demo-viewer/", "/skill/respawn-lab/", "/skill/trainer/"];

export default function FfaHome() {
  const { lang } = useLang();
  const t = copy[lang];
  useEffect(() => {
    document.title = t.title;
    document.documentElement.lang = lang;
  }, [lang, t.title]);
  return (
    <div className="ffa-landing">
      <main className="ffa-wrap">
        <section className="ffa-hero" aria-labelledby="ffa-title">
          <figure className="ffa-cover">
            <img className="ffa-cover-shot" src="/assets/ffa-editorial/almost-lost.jpg" alt="Almost Lost" width="1920" height="1080" fetchPriority="high" />
            <a className="ffa-game-badge" href="https://store.steampowered.com/app/282440/Quake_Live/" aria-label={t.gameLink}>
              <img src="/assets/branding/quake-live-logo.png" alt="Quake Live" width="512" height="128" />
            </a>
            <div className="ffa-cover-text">
              <p className="ffa-eyebrow">{t.eyebrow}</p>
              <h1 id="ffa-title">
                <img src="/assets/ffa-brand/arena1-ffa-two-line.svg" alt="ARENA1 FFA" width="736" height="278" />
              </h1>
            </div>
            <figcaption>{t.shotCredit}</figcaption>
          </figure>
          <div className="ffa-hero-details">
            <p className="ffa-lead">{t.lead}</p>
            <div className="ffa-actions">
              <a className="ffa-cta ffa-cta-secondary" href={communityDiscord}>{t.discord}</a>
            </div>
            <p className="ffa-status">{t.status}</p>
          </div>
        </section>
        <dl className="ffa-stats" aria-label={t.stats}>
          {t.metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
        <div className="ffa-grid">
          <section className="ffa-panel" id="format" aria-labelledby="ffa-rules">
            <h2 id="ffa-rules">{t.rules}</h2>
            <ul>{t.ruleItems.map((item) => <li key={item}>{item}</li>)}</ul>
          </section>
          <section className="ffa-panel" id="participate" aria-labelledby="ffa-join">
            <h2 id="ffa-join">{t.join}</h2>
            <ol>{t.steps.map((item) => <li key={item}>{item}</li>)}</ol>
          </section>
        </div>
        <section className="ffa-panel" id="draw" aria-labelledby="ffa-draw">
          <h2 id="ffa-draw">{t.draw}</h2>
          <ol>{t.drawItems.map((item) => <li key={item}>{item}</li>)}</ol>
        </section>
      </main>
      <footer className="ffa-wrap ffa-footer">
        <div className="ffa-footer-group">
          <a className="ffa-footer-brand" href="/" aria-label="ARENA1">
            <img src="/assets/arena1-unified/brand-dark-v1.svg" alt="" width="936" height="200" className="ffa-footer-logo-dark" />
            <img src="/assets/arena1-unified/brand-light-v1.svg" alt="" width="936" height="200" className="ffa-footer-logo-light" />
          </a>
          <p>{t.footerTagline}</p>
        </div>
        <nav className="ffa-footer-group" aria-label={t.footerTournament}>
          <h2>{t.footerTournament}</h2>
          <a href="#format">{t.footerRules}</a>
          <a href="#draw">{t.draw}</a>
          <a href="#participate">{t.footerJoin}</a>
        </nav>
        <nav className="ffa-footer-group" aria-label={t.tools}>
          <h2>{t.tools}</h2>
          {t.toolNames.map((name, idx) => <a key={toolPaths[idx]} href={toolPaths[idx]}>{name}</a>)}
        </nav>
        <nav className="ffa-footer-group" aria-label={t.footerContact}>
          <h2>{t.footerContact}</h2>
          <a href={communityDiscord}>{t.footerCommunity}</a>
        </nav>
      </footer>
    </div>
  );
}
