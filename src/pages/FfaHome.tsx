import { useEffect } from "react";
import { useLang } from "../hooks/useLang";
import "./ffa-home.css";

const copy = {
  ru: {
    title: "ARENA1 FFA · Пилот Quake Live",
    eyebrow: "Quake Live / закрытый пилот",
    lead: "Один матч на Almost Lost, восемь игроков. Каждый за себя. После игры хотим собрать лучшие моменты во фрагмув.",
    status: "Дата пока не объявлена. Регистрация ещё не открыта.",
    action: "Как попасть в пилот",
    shotCredit: "Almost Lost · Кадр карты из Quake Live",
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
    lead: "One match on Almost Lost. Eight players, every player for themselves. After the match, we plan to make a highlight reel.",
    status: "The date hasn't been announced. Registration is not open yet.",
    action: "How to join",
    shotCredit: "Almost Lost · Quake Live map screenshot",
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
                <img src="/assets/ffa-brand/arena1-ffa-edge-ink.svg" alt="ARENA1 FFA" width="736" height="278" />
              </h1>
            </div>
            <figcaption>{t.shotCredit}</figcaption>
          </figure>
          <div className="ffa-hero-details">
            <p className="ffa-lead">{t.lead}</p>
            <a className="ffa-cta" href="#participate">{t.action}</a>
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
        <nav aria-label={t.tools}>
          {t.toolNames.map((name, idx) => <a key={toolPaths[idx]} href={toolPaths[idx]}>{name}</a>)}
        </nav>
      </footer>
    </div>
  );
}
