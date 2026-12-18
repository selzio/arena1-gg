import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from "react";
import { useLang } from "../hooks/useLang";
import { useIsMobile } from "../hooks/useIsMobile";
import { Seo } from "../components/Seo";
import { C } from "../theme";

type Item = "ra" | "mh";
type Mode = Item | "mix";
type Card = { pickup: number; respawn: number; item: Item };
type Review = Card & { answer: number; ok: boolean };
const icons = { ra: "/respawn-lab/icons/iconr_red.png", mh: "/respawn-lab/icons/iconh_mega.png" };
const items = ["ra", "mh"] as const;
const offsets = { ra: 25, mh: 35 };
export const practiceSeconds = Array.from({length: 60}, (_, s) => s).filter(s => s % 5 !== 0);
export function makeCards(mode: Mode, rng = Math.random): Card[] {
  const seconds = [...practiceSeconds];
  for (let i = seconds.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [seconds[i], seconds[j]] = [seconds[j], seconds[i]];
  }
  return seconds.map(pickup => {
    const item = mode === "mix" ? (rng() < .5 ? "ra" : "mh") : mode;
    return { pickup, item, respawn: (pickup + offsets[item]) % 60 };
  });
}
const copy = {
  ru: { subtitle: "Тренажёр таймингов Quake Live", ra: "Красная броня", mh: "Мега", mix: "Микс", start: "Начать тренировку", about: "48 карточек без секунд, кратных пяти", check: "Проверить", pick: "Подобрали в", ask: "Когда следующий респаун?", field: "Секунды следующего респауна", good: "Верно", bad: "Правильный ответ", errors: "Ошибки", card: "Карточка", time: "Время", result: "Результат", correct: "верных ответов", byItem: "Разбор по предметам", notPlayed: "Не было в этой тренировке", clear: "Без ошибок", pickup: "Подобрали", yours: "Твой ответ", expected: "Верно", retry: "Повторить", back: "К режимам" },
  en: { subtitle: "Quake Live timing trainer", ra: "Red Armor", mh: "Mega Health", mix: "Mix", start: "Start training", about: "48 cards, skipping multiples of five", check: "Check", pick: "Picked up at", ask: "When is the next respawn?", field: "Next respawn seconds", good: "Correct", bad: "Correct answer", errors: "Errors", card: "Card", time: "Time", result: "Result", correct: "correct answers", byItem: "Review by item", notPlayed: "Not in this session", clear: "No errors", pickup: "Pickup", yours: "Your answer", expected: "Correct", retry: "Retry", back: "Back to modes" },
};
const fmt = (s: number) => ":" + String(s).padStart(2, "0");
const clock = (s: number) => Math.floor(s / 60) + fmt(s % 60);
const button: CSSProperties = { fontFamily: "inherit", fontWeight: 750, fontSize: 13, color: "#fff", background: "#b63329", border: 0, minHeight: 44, padding: "10px 16px", cursor: "pointer" };
const panel: CSSProperties = { border: `1px solid ${C.border}`, background: C.bgCard, padding: "14px 16px" };

function ItemIcon({item, size=28}: {item:Item;size?:number}) {
  return <img src={icons[item]} width={size} height={size} alt="" style={{display:"inline-block",objectFit:"contain",verticalAlign:"middle"}} />;
}

export default function Trainer() {
  const {lang} = useLang();
  const mobile = useIsMobile();
  const t = copy[lang];
  const [mode, setMode] = useState<Mode>("ra");
  const [screen, setScreen] = useState<"start"|"play"|"results">("start");
  const [cards, setCards] = useState<Card[]>([]);
  const [review, setReview] = useState<Review[]>([]);
  const [idx, setIdx] = useState(0);
  const [value, setValue] = useState("");
  const [feedback, setFeedback] = useState<Review|null>(null);
  const [seconds, setSeconds] = useState(0);
  const startedAt = useRef(0);
  const lock = useRef(false);
  const input = useRef<HTMLInputElement>(null);
  const card = cards[idx];
  const correct = review.filter(x => x.ok).length;
  useEffect(() => {
    if (screen !== "play") return;
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now()-startedAt.current)/1000)), 250);
    return () => clearInterval(timer);
  }, [screen]);
  useEffect(() => {
    if (!feedback || screen !== "play") return;
    const timer = window.setTimeout(() => {
      if (idx + 1 === cards.length) setScreen("results");
      else { setIdx(idx + 1); setValue(""); }
      lock.current = false;
      setFeedback(null);
    }, feedback.ok ? 460 : 1450);
    return () => clearTimeout(timer);
  }, [feedback, idx, cards.length, screen]);

  function start() {
    startedAt.current = Date.now();
    lock.current = false;
    setSeconds(0); setReview([]); setCards(makeCards(mode));
    setIdx(0); setValue(""); setFeedback(null); setScreen("play");
  }
  function check(e: FormEvent) {
    e.preventDefault();
    const answer = Number(value);
    if (!card || lock.current || !/^\d{1,2}$/.test(value) || answer > 59) return;
    lock.current = true;
    const result = {...card, answer, ok: answer === card.respawn};
    setReview(old => [...old, result]); setFeedback(result);
    input.current?.focus({preventScroll:true});
  }

  return <main style={{minHeight:"100svh",boxSizing:"border-box",padding:mobile ? "96px 12px 36px" : "113px 20px 48px",color:C.heading,fontFamily:"Xolonium,Tektur,system-ui,sans-serif"}}>
    <Seo path="/skill/trainer" title={t.subtitle} description={t.about} />
    <div style={{width:"100%",maxWidth:560,margin:"0 auto"}}>
      {screen === "start" && <section style={{textAlign:"center"}}>
        <p style={{letterSpacing:".38em",fontSize:11,margin:"0 0 7px",color:"#ff806c"}}>ARENA1</p>
        <h1 style={{fontSize:"clamp(27px,6vw,42px)",margin:"0 0 4px",lineHeight:1.1}}>TIMING TRAINER</h1>
        <p style={{margin:"10px 0 16px",color:C.muted}}>{t.subtitle}</p>
        <div style={{display:"grid",gridTemplateColumns:"repeat(3,minmax(0,1fr))",gap:3,marginBottom:12}}>
          {([...items,"mix"] as const).map(choice => <button key={choice} type="button" aria-pressed={mode===choice} onClick={()=>setMode(choice)} style={{...button,padding:mobile?"10px 4px":"13px 5px",background:mode===choice?"#2e211e":C.bgCard,borderTop:mode===choice?"3px solid #ff806c":`3px solid ${C.border}`,display:"grid",justifyItems:"center",gap:5,alignContent:"center"}}>
            <span style={{display:"flex",alignItems:"center",justifyContent:"center",gap:5}}>
              {choice==="mix" ? <><ItemIcon item="ra" size={24}/><ItemIcon item="mh" size={24}/></> : <ItemIcon item={choice}/>}
            </span><span>{t[choice]}</span>
          </button>)}
        </div>
        <button onClick={start} style={{...button,width:"100%"}}>{t.start}</button>
        <p style={{fontSize:12,margin:"10px 0",color:C.muted}}>{t.about}</p>
      </section>}

      {screen==="play" && card && <section>
        <div aria-hidden="true" style={{height:3,background:C.border}}><div style={{height:3,width:`${(review.length/cards.length)*100}%`,background:"#ff806c"}}/></div>
        <div style={{display:"flex",flexWrap:"wrap",justifyContent:"space-between",gap:"6px 12px",padding:"10px 0",fontSize:12}}>
          <span>{t.card} <strong>{idx+1}/{cards.length}</strong></span><span>{t.good}: {correct}</span><span>{t.errors}: {review.length-correct}</span><span>{t.time}: {clock(seconds)}</span>
        </div>
        <div style={{...panel,textAlign:"center",padding:mobile?"12px 8px 8px":"20px 16px 12px",borderColor:feedback?(feedback.ok?"#4ade80":"#f87171"):C.border}}>
          <div aria-label={t[card.item]} role="img" style={{display:"flex",justifyContent:"center",alignItems:"center"}}><ItemIcon item={card.item} size={34}/></div>
          <div style={{fontSize:"clamp(44px,12vw,66px)",lineHeight:1.14,fontWeight:900,color:"#ff806c",fontVariantNumeric:"tabular-nums"}} aria-label={t.pick+" "+fmt(card.pickup)}>{fmt(card.pickup)}</div>
          <div style={{fontSize:14}}>{t.ask}</div>
          <div role="status" style={{minHeight:24,marginTop:6,fontSize:15,color:feedback?.ok?"#4ade80":"#f87171"}}>{feedback && `${feedback.ok?t.good:t.bad}: ${fmt(feedback.respawn)}`}</div>
        </div>
        <form onSubmit={check} style={{display:"flex",alignItems:"stretch",gap:6,marginTop:8}}>
          <input ref={input} aria-label={t.field} type="text" inputMode="numeric" pattern="[0-9]{1,2}" autoComplete="off" enterKeyHint="go" maxLength={2} value={value} onChange={e=>{if(!lock.current&&/^\d{0,2}$/.test(e.target.value))setValue(e.target.value)}} placeholder="ss" style={{flex:1,minWidth:0,textAlign:"center",font:"700 23px Xolonium,system-ui",color:C.heading,background:C.inputBg,border:`1px solid ${C.inputBorder}`,minHeight:45}}/>
          <button type="submit" disabled={!!feedback || !value || Number(value)>59} style={{...button,opacity:feedback||!value||Number(value)>59 ? .58 : 1}}>{t.check}</button>
        </form>
      </section>}

      {screen==="results" && <section>
        <h1 style={{fontSize:27,margin:"0 0 8px"}}>{t.result}: {correct}/{cards.length}</h1>
        <p style={{color:C.muted,margin:"0 0 20px"}}>{t.correct} · {t.time.toLowerCase()} {clock(seconds)}</p>
        <h2 style={{fontSize:18,margin:"0 0 10px"}}>{t.byItem}</h2>
        {items.map(item=>{
          const entries=review.filter(x=>x.item===item);
          const errors=entries.filter(x=>!x.ok);
          return <section key={item} style={{...panel,marginBottom:9}}>
            <h3 style={{fontSize:15,display:"flex",alignItems:"center",gap:8,margin:"0 0 6px"}}><ItemIcon item={item}/>{t[item]}</h3>
            <p style={{fontSize:13,color:C.muted,margin:"0 0 4px"}}>{entries.length?`${t.errors}: ${errors.length}/${entries.length}`:t.notPlayed}</p>
            {entries.length>0 && (errors.length===0 ? <span style={{fontSize:13}}>{t.clear}</span> :
              <table aria-label={t[item]} style={{width:"100%",textAlign:"left",fontSize:13,borderCollapse:"collapse",fontVariantNumeric:"tabular-nums"}}>
                <thead><tr><th>{t.pickup}</th><th>{t.yours}</th><th>{t.expected}</th></tr></thead>
                <tbody>{errors.map(e=><tr key={e.pickup}><td>{fmt(e.pickup)}</td><td style={{color:"#f87171"}}>{fmt(e.answer)}</td><td style={{color:"#4ade80"}}>{fmt(e.respawn)}</td></tr>)}</tbody>
              </table>)}
          </section>
        })}
        <div style={{display:"flex",gap:8,marginTop:16}}>
          <button onClick={start} style={{...button,flex:1}}>{t.retry}</button>
          <button onClick={()=>setScreen("start")} style={{...button,flex:1,background:C.bgCard,border:`1px solid ${C.border}`}}>{t.back}</button>
        </div>
      </section>}
    </div>
  </main>;
}
