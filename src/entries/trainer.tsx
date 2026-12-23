import { createRoot } from "react-dom/client";
import { HelmetProvider } from "react-helmet-async";
import Trainer from "../pages/Trainer";
import { LangProvider, useLang } from "../hooks/useLang";

function TrainerShell() {
  const { setLang } = useLang();
  return <div>
    <header hidden aria-hidden="true">
      <button type="button" onClick={() => setLang("ru")}>RU</button>
      <button type="button" onClick={() => setLang("en")}>EN</button>
    </header>
    <Trainer />
  </div>;
}
const root = document.getElementById("root");
if (root) createRoot(root).render(<HelmetProvider><LangProvider><TrainerShell /></LangProvider></HelmetProvider>);
