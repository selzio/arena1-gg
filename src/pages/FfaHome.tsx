import { useEffect } from "react";
import { useLang } from "../hooks/useLang";
import "./ffa-home.css";

const communityDiscord = "https://discord.gg/fGrjNUSkx";

const copy = {
  ru: {
    title: "ARENA1 FFA · Турнир по Quake Live",
    eyebrow: "Турнир по Quake Live · Free For All",
    lead: "Мы хотим сделать большой чемпионат по Quake Live FFA. Начинаем с одного закрытого матча на Almost Lost, чтобы проверить формат вместе с игроками и стримерами. Хочешь сыграть или показать матч на своём стриме? Присоединяйся к пилоту, когда откроется запись.",
    gameLabel: "Игра турнира",
    gameLink: "Quake Live в Steam",
    status: "Дата пока не объявлена. Регистрация ещё не открыта.",
    action: "Как участвовать",
    discord: "Общий Discord",
    shotCredit: "Almost Lost · Кадр карты из Quake Live",
    stats: "Параметры матча",
    metrics: [["Карта", "Almost Lost"], ["Игроки", "8 мест"], ["Фраглимит", "55 фрагов"], ["Таймлимит", "10 минут"]],
    rules: "Как играем",
    ruleItems: ["Режим Free For All: каждый играет за себя.", "Матч стартует, когда все активные игроки нажмут Ready.", "Матч заканчивается, когда кто-то набирает 55 фрагов или проходит 10 минут.", "Ещё 8 мест зарезервированы для наблюдателей и стримеров. Это не игровые слоты."],
    join: "Как участвовать",
    steps: ["Когда откроется запись, укажи, хочешь ли сыграть или стримить, и оставь свой контакт в Steam.", "После подтверждения получишь приглашение в закрытый канал пилота в Discord.", "В канале будут время, адрес сервера и пароль к матчу. Пароль на сайте не публикуется."],
    footerTagline: "Независимый турнир сообщества Quake Live.",
    footerTournament: "Турнир",
    footerRules: "Правила",
    footerJoin: "Как участвовать",
    footerContact: "Связь и партнёрство",
    footerCommunity: "Общий Discord",
    tools: "Инструменты ARENA1",
    toolNames: ["Демовьюер", "Respawn Lab", "Тренажёр таймингов"],
  },
  en: {
    title: "ARENA1 FFA · Quake Live Tournament",
    eyebrow: "Quake Live · Free For All Tournament",
    lead: "We want to build a major Quake Live FFA championship. We’re starting with one closed match on Almost Lost to test the format with players and streamers. Want to play or stream the match? Join the pilot when sign-ups open.",
    gameLabel: "Tournament game",
    gameLink: "Quake Live on Steam",
    status: "The date hasn't been announced. Registration is not open yet.",
    action: "How to take part",
    discord: "Community Discord",
    shotCredit: "Almost Lost · Quake Live map screenshot",
    stats: "Match settings",
    metrics: [["Map", "Almost Lost"], ["Players", "8 slots"], ["Frag limit", "55 frags"], ["Time limit", "10 minutes"]],
    rules: "Match rules",
    ruleItems: ["Free For All: every player for themselves.", "The match starts when all active players mark themselves Ready.", "The match ends when a player reaches 55 frags or 10 minutes have elapsed, whichever comes first.", "Eight more slots are reserved for spectators and streamers. These are not playing slots."],
    join: "How to take part",
    steps: ["When sign-ups open, tell us whether you want to play or stream and leave your Steam contact.", "Once confirmed, you’ll receive an invitation to the private pilot channel on Discord.", "The match time, server address and password will be posted in that channel. The password won't be published on this site."],
    footerTagline: "An independent Quake Live community tournament.",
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
            <div className="ffa-cover-text">
              <p className="ffa-eyebrow">{t.eyebrow}</p>
              <h1 id="ffa-title">
                <img src="/assets/ffa-brand/arena1-ffa-original.svg" alt="ARENA1 FFA" width="736" height="278" />
              </h1>
            </div>
            <figcaption>{t.shotCredit}</figcaption>
          </figure>
          <div className="ffa-hero-details">
            <div className="ffa-game">
              <span>{t.gameLabel}</span>
              <a href="https://store.steampowered.com/app/282440/Quake_Live/" aria-label={t.gameLink}>
                <img src="/assets/branding/quake-live-logo.png" alt="Quake Live" width="512" height="128" />
              </a>
            </div>
            <p className="ffa-lead">{t.lead}</p>
            <div className="ffa-actions">
              <a className="ffa-cta" href="#participate">{t.action}</a>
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
