import { useEffect } from "react";
import { useLang } from "../hooks/useLang";
import "./ffa-home.css";

const copy = {
  ru: {
    title: "ARENA1 FFA · Пилот Quake Live",
    eyebrow: "Quake Live / закрытый пилот",
    issue: "ТУРНИРНЫЙ АРХИВ / № 01",
    imageAlt: "Каменный двор Almost Lost с мостами под оранжевым небом",
    imageCredit: "Кадр карты из Quake Live",
    file: "КАРТОЧКА МАТЧА",
    stepTag: "РЕГЛАМЕНТ",
    entryTag: "ДОПУСК",
    lead: "Один матч на Almost Lost, восемь игроков. Каждый за себя. После игры хотим собрать лучшие моменты во фрагмув.",
    status: "Дата пока не объявлена. Регистрация ещё не открыта.",
    action: "Как попасть в пилот",
    stats: "Параметры матча",
    metrics: [["Карта", "Almost Lost"], ["Игроки", "8 мест"], ["Фраглимит", "55 фрагов"], ["Таймлимит", "10 минут"]],
    rules: "Как играем",
    ruleItems: ["Режим Free For All: каждый играет за себя.", "Матч стартует, когда все активные игроки нажмут Ready. Зрителям нажимать Ready не нужно.", "Матч заканчивается, когда кто-то набирает 55 фрагов или проходит 10 минут.", "Ещё 8 мест зарезервированы для наблюдателей и стримеров. Это не игровые слоты."],
    join: "Как попасть в пилот",
    steps: ["Когда на этой странице откроется запись, оставь свой контакт в Steam.", "После подтверждения участия получишь приглашение в закрытый канал пилота в Discord.", "В канале будут время, адрес сервера и пароль к матчу. Пароль на сайте не публикуется."],
    tools: "Инструменты ARENA1",
    toolNames: ["Демовьюер", "Respawn Lab", "Тренажёр таймингов"],
  },
  en: {
    title: "ARENA1 FFA · Quake Live Pilot",
    eyebrow: "Quake Live / closed pilot",
    issue: "TOURNAMENT ARCHIVE / NO. 01",
    imageAlt: "The stone courtyard and bridges of Almost Lost under an orange sky",
    imageCredit: "Quake Live map screenshot",
    file: "MATCH FILE",
    stepTag: "RULEBOOK",
    entryTag: "PLAYER ENTRY",
    lead: "One match on Almost Lost. Eight players, every player for themselves. After the match, we plan to make a highlight reel.",
    status: "The date hasn't been announced. Registration is not open yet.",
    action: "How to join",
    stats: "Match settings",
    metrics: [["Map", "Almost Lost"], ["Players", "8 slots"], ["Frag limit", "55 frags"], ["Time limit", "10 minutes"]],
    rules: "Match rules",
    ruleItems: ["Free For All: every player for themselves.", "The match starts when all active players mark themselves Ready. Spectators don't need to ready up.", "The match ends when a player reaches 55 frags or 10 minutes have elapsed, whichever comes first.", "Eight more slots are reserved for spectators and streamers. These are not playing slots."],
    join: "How to join the pilot",
    steps: ["Leave your Steam contact here once registration opens.", "After your spot is confirmed, you'll receive an invitation to the private Discord channel for the pilot.", "The match time, server address and password will be posted in that channel. The password won't be published on this site."],
    tools: "ARENA1 tools",
    toolNames: ["Demo Viewer", "Respawn Lab", "Timing Trainer"],
  },
};
const media = "/assets/ffa-editorial/";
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
        <div className="ffa-masthead">
          <img className="ffa-wordmark" src={media + "arena1-lockup.svg"} width="936" height="200" alt="ARENA1" />
          <span className="ffa-issue">{t.issue}</span>
        </div>
        <section className="ffa-hero" aria-labelledby="ffa-title">
          <div className="ffa-titleblock">
            <p className="ffa-eyebrow">{t.eyebrow}</p>
            <h1 id="ffa-title">ARENA1 <span>FFA</span></h1>
          </div>
          <figure className="ffa-cover">
            <img src={media + "almost-lost.jpg"} alt={t.imageAlt} width="1920" height="1080" fetchPriority="high" />
            <figcaption><strong>01 / ALMOST LOST</strong><span>{t.imageCredit}</span></figcaption>
          </figure>
          <div className="ffa-intro">
            <p className="ffa-lead">{t.lead}</p>
            <p className="ffa-status">{t.status}</p>
            <a className="ffa-cta" href="#participate">{t.action} <span aria-hidden="true">↓</span></a>
          </div>
        </section>
        <div className="ffa-rule"><span>{t.file}</span><span>01 / FFA</span></div>
        <dl className="ffa-stats" aria-label={t.stats}>
          {t.metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
        </dl>
        <div className="ffa-grid">
          <section className="ffa-panel" id="format" aria-labelledby="ffa-rules">
            <p className="ffa-section-tag">01 / {t.stepTag}</p>
            <h2 id="ffa-rules">{t.rules}</h2>
            <ul>{t.ruleItems.map((item) => <li key={item}>{item}</li>)}</ul>
          </section>
          <section className="ffa-panel" id="participate" aria-labelledby="ffa-join">
            <p className="ffa-section-tag">02 / {t.entryTag}</p>
            <h2 id="ffa-join">{t.join}</h2>
            <ol>{t.steps.map((item) => <li key={item}>{item}</li>)}</ol>
          </section>
        </div>
      </main>
      <footer className="ffa-wrap ffa-footer">
        <nav aria-label={t.tools}>
          {t.toolNames.map((name, idx) => <a key={toolPaths[idx]} href={toolPaths[idx]}>{name}</a>)}
        </nav>
      </footer>
    </div>
  );
}
