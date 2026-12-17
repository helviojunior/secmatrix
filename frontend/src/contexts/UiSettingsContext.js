import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
} from "react";
import api from "lib/api";

// Resolve a stored branding value. External URLs (http/data/blob) and
// same-origin paths (/api/..., /assets/...) are all used as-is.
export const resolveBrandingUrl = (value) => value || "";

// Defaults — must mirror the backend UiSettings model defaults. Branding is now
// served as local static assets (frontend/public), not from an external host.
export const UI_DEFAULTS = {
  logoUrl: "/brand/secmatrix-dark.svg",
  logoAlignment: "center", // left | center | right
  sidebarActiveColor: "#34d399", // emerald-400
  faviconUrl: "/favicon.ico",
  companyName: "SecMatrix",
};

const UiSettingsContext = createContext(null);

const applyFavicon = (url) => {
  if (!url) return;
  try {
    const links = document.querySelectorAll("link[rel~='icon']");
    if (links.length === 0) {
      const link = document.createElement("link");
      link.rel = "icon";
      link.href = url;
      document.head.appendChild(link);
      return;
    }
    links.forEach((link) => {
      link.href = url;
    });
  } catch {
    // ignore DOM failures
  }
};

export function UiSettingsProvider({ children }) {
  const [uiSettings, setUiSettings] = useState(UI_DEFAULTS);

  const reloadUiSettings = useCallback(async () => {
    try {
      const { data } = await api.get("/api/ui-settings/");
      const next = {
        logoUrl: resolveBrandingUrl(data.logo_url || UI_DEFAULTS.logoUrl),
        logoAlignment: data.logo_alignment || UI_DEFAULTS.logoAlignment,
        sidebarActiveColor:
          data.sidebar_active_color || UI_DEFAULTS.sidebarActiveColor,
        faviconUrl: resolveBrandingUrl(data.favicon_url || UI_DEFAULTS.faviconUrl),
        companyName: data.company_name || UI_DEFAULTS.companyName,
      };
      setUiSettings(next);
      applyFavicon(next.faviconUrl);
    } catch {
      // Keep defaults on failure.
      applyFavicon(UI_DEFAULTS.faviconUrl);
    }
  }, []);

  useEffect(() => {
    reloadUiSettings();
  }, [reloadUiSettings]);

  return (
    <UiSettingsContext.Provider value={{ ...uiSettings, reloadUiSettings }}>
      {children}
    </UiSettingsContext.Provider>
  );
}

export function useUiSettings() {
  const ctx = useContext(UiSettingsContext);
  if (!ctx) {
    throw new Error("useUiSettings must be used within UiSettingsProvider");
  }
  return ctx;
}
