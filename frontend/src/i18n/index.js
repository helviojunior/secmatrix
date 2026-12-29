import React, { createContext, useContext, useState, useCallback, useEffect } from "react";
import { LOCALES } from "./locales";
import {
  FALLBACK, initialLanguage, normalize, withSystemDefault, writeLanguageCookie,
} from "lib/language";
import { formatDate, formatDateTime, formatTime } from "lib/datetime";

// A resolucao do idioma pre-login vive em lib/language.js: e decisao pura, e
// aqui ha JSX — um teste em node nao consegue carregar este arquivo.
export {
  SUPPORTED, FALLBACK, LANGUAGE_COOKIE, normalize, readLanguageCookie,
  browserLanguage, detectBrowserLanguage, writeLanguageCookie,
  countryLanguage, COUNTRY_LANGUAGE,
} from "lib/language";

export const LANGUAGE_OPTIONS = [
  { value: "en", label: "English" },
  { value: "pt-br", label: "Português (Brasil)" },
];

const I18nContext = createContext(null);

export function I18nProvider({ children }) {
  // O estado carrega a ORIGEM do idioma, e nao so o idioma: e ela que decide
  // se o padrao do sistema (que chega depois, no /api/auth/config/) pode ou
  // nao sobrescrever o que ja esta valendo.
  const [state, setState] = useState(initialLanguage);
  const lang = state.lang;

  // Adota um idioma (o da Company do usuario autenticado, por exemplo).
  const setLanguage = useCallback((value) => {
    setState({ lang: normalize(value) || FALLBACK, source: "explicit" });
  }, []);

  /** Aplica o padrão do sistema, que chega pelo /api/auth/config/.
   *
   *  Só quando nem o cookie nem o navegador responderam — é o TERCEIRO degrau
   *  da ordem, não o primeiro. Aplicá-lo sempre desfaria a escolha de quem
   *  trocou o idioma e a de quem tem o navegador configurado. */
  const adoptSystemDefault = useCallback((value) => {
    setState((s) => withSystemDefault(s, value));
  }, []);

  // Volta ao idioma de quem não está autenticado (ex.: logout). NÃO volta ao
  // navegador: o cookie sobrevive à sessão de propósito, e quem escolheu
  // português continua vendo a tela de login em português depois de sair.
  const resetLanguage = useCallback(() => {
    setState(initialLanguage());
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute("lang", lang);
  }, [lang]);

  // "Depois de definido uma vez, armazena e usa o cookie": assim que o idioma
  // esta resolvido por uma origem REAL (cookie, pais, navegador, padrao do
  // sistema ou selecao explicita), grava o cookie — a partir daqui ele e' o 1o
  // degrau e a resolucao nao recomeca. Nao grava no degrau provisorio
  // "fallback" (antes de o /api/auth/config/ responder): fixar "en" ali
  // impediria o padrao do sistema de aplicar depois.
  useEffect(() => {
    if (state.source && state.source !== "fallback") {
      writeLanguageCookie(state.lang);
    }
  }, [state.lang, state.source]);

  const t = useCallback(
    (key, fallbackText) => {
      const table = LOCALES[lang] || LOCALES[FALLBACK];
      return table[key] ?? LOCALES[FALLBACK][key] ?? fallbackText ?? key;
    },
    [lang]
  );

  // Interpolação simples: t("x.y", "…") com {placeholders}.
  const tf = useCallback(
    (key, params = {}, fallbackText) => {
      const text = t(key, fallbackText);
      return Object.keys(params).reduce(
        (acc, k) => acc.replaceAll(`{${k}}`, params[k]),
        text
      );
    },
    [t]
  );

  // Datas conforme o idioma (EN mm/dd/yyyy, PT dd/mm/yyyy). Ligados ao `lang`
  // atual para que a troca de idioma reformate as datas na hora.
  const fmtDate = useCallback((value) => formatDate(value, lang), [lang]);
  const fmtDateTime = useCallback((value, opts) => formatDateTime(value, lang, opts), [lang]);
  const fmtTime = useCallback((value, opts) => formatTime(value, opts), []);

  return (
    <I18nContext.Provider
      value={{ lang, setLanguage, resetLanguage, adoptSystemDefault, t, tf, fmtDate, fmtDateTime, fmtTime }}>
      {children}
    </I18nContext.Provider>
  );
}

export function useI18n() {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used within I18nProvider");
  return ctx;
}

// Escolhe o rótulo de um dado de referência (OWASP/MITRE) conforme o idioma
// atual. Esses dados vêm do backend em inglês (`name`/`description`) e, quando
// existe, em português (`*_pt`). Em pt-br mostramos o português (caindo para o
// inglês quando vazio); nos demais idiomas mostramos o inglês (caindo para o
// português). Evita o antigo `name_pt || name`, que deixava tudo em português.
export function localizedName(lang, en, pt) {
  return lang === "pt-br" ? (pt || en) : (en || pt);
}
