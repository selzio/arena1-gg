import { createContext, useContext, useEffect, type FC, type ReactNode } from "react";

export type Theme = "dark" | "light";
interface ThemeCtx {
  theme: Theme;
  setTheme: (t: Theme) => void;
  toggle: () => void;
}

const dark: ThemeCtx = { theme: "dark", setTheme: () => {}, toggle: () => {} };
const Ctx = createContext<ThemeCtx>(dark);
export const useTheme = () => useContext(Ctx);

export const ThemeProvider: FC<{ children: ReactNode }> = ({ children }) => {
  useEffect(() => {
    document.documentElement.dataset.theme = "dark";
    try { localStorage.setItem("arena1-theme", "dark"); } catch {}
  }, []);
  return <Ctx.Provider value={dark}>{children}</Ctx.Provider>;
};
