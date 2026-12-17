import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { LangProvider } from "../../src/hooks/useLang";
import { ThemeProvider } from "../../src/hooks/useTheme";
import { TopNav } from "../../src/components/TopNav";
import FfaHome from "../../src/pages/FfaHome";
import "../../src/index.css";

createRoot(document.getElementById("root")!).render(
  <ThemeProvider><LangProvider><BrowserRouter>
    <div onClickCapture={(e) => {
      const link = (e.target as Element).closest("a[href]");
      if (!(link instanceof HTMLAnchorElement) || e.button !== 0 || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || link.target) return;
      const href = new URL(link.href);
      // The standalone Mac landing has no client-side routes for other pages.
      if (href.origin === location.origin && href.pathname !== "/") {
        e.preventDefault();
        location.assign(href.href);
      }
    }}>
      <header><TopNav /></header><FfaHome />
    </div>
  </BrowserRouter></LangProvider></ThemeProvider>
);
