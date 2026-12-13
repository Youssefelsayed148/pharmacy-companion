import { useSyncExternalStore } from "react";
import { ar } from "./ar";
import { en, type Strings } from "./en";

export type { Strings };
export type Lang = "en" | "ar";
const dicts: Record<Lang, Strings> = { en, ar };

function readLang(): Lang {
  try { return localStorage.getItem("lang") === "ar" ? "ar" : "en"; } catch { return "en"; }
}

let current: Lang = readLang();
const listeners = new Set<() => void>();

/** All UI text. It always reads the current language, so components keep `import { s }`; changing the language remounts the tree (see LangRoot). */
export const s: Strings = new Proxy({} as Strings, {
  get: (_t, key) => dicts[current][key as keyof Strings],
});

export const getLang = () => current;
export const isRtl = () => current === "ar";

/** Locale for numbers and dates. Western digits in both languages (a deliberate choice for the pharmacy). */
export const numberLocale = () => (current === "ar" ? "en-US" : undefined);
export const dateLocale = () => (current === "ar" ? "ar-EG-u-nu-latn" : undefined);

export function applyLangToDocument(lang: Lang) {
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
}

/** The chosen language is remembered per browser, like the theme. */
export function setLang(lang: Lang) {
  if (lang === current) return;
  current = lang;
  try { localStorage.setItem("lang", lang); } catch { /* storage may be unavailable */ }
  applyLangToDocument(lang);
  listeners.forEach((l) => l());
}

export function useLang(): Lang {
  return useSyncExternalStore((cb) => { listeners.add(cb); return () => { listeners.delete(cb); }; }, () => current);
}
