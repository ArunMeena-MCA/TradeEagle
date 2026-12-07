/** Shared by the server layout (inline script) and the client theme hook — keep this module free of "use client". */
export type Theme = "dark" | "light";
export const THEME_STORAGE_KEY = "te-theme";

/**
 * Runs in <head> before first paint: stored choice, else the OS preference, else dark.
 * Keeps the page from flashing the wrong theme on load.
 */
export const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem("${THEME_STORAGE_KEY}");if(t!=="light"&&t!=="dark"){t=window.matchMedia("(prefers-color-scheme: light)").matches?"light":"dark"}document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme="dark"}})();`;
