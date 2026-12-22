import { Moon, Sun } from "lucide-react";
import { useState, useEffect } from "react";

const root = document.documentElement;
try {
  root.classList.toggle("dark", localStorage.getItem("theme") === "dark");
} catch {
  /* Browser storage may be disabled. */
}

export function ThemeToggle() {
  const [dark, setDark] = useState(root.classList.contains("dark"));
  useEffect(() => {
    const sync = () => setDark(root.classList.contains("dark"));
    window.addEventListener("themechange", sync);
    return () => window.removeEventListener("themechange", sync);
  }, []);
  return (
    <button
      type="button"
      className="theme"
      aria-label={dark ? "Use light theme" : "Use dark theme"}
      onClick={() => {
        root.classList.toggle("dark", !dark);
        window.dispatchEvent(new Event("themechange"));
        try {
          localStorage.setItem("theme", dark ? "light" : "dark");
        } catch {
          /* Apply for this page only. */
        }
      }}
    >
      {dark ? <Sun /> : <Moon />}
    </button>
  );
}
