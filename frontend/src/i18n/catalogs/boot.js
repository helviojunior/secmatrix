// Catálogo: tela de status de inicialização (antes do roteamento), exibida
// enquanto a 1ª chamada a /api/auth/config/ está em andamento ou quando falha
// (backend iniciando / 502). Evita cair erroneamente na tela de login.
const boot = {
  en: {
    "boot.loadingTitle": "Loading…",
    "boot.loadingMessage": "Starting the application.",
    "boot.errorTitle": "Application unavailable",
    "boot.errorMessage":
      "The application is starting or temporarily unavailable. This usually clears up on its own in a few moments.",
    "boot.retrying": "Reconnecting automatically…",
    "boot.retryNow": "Try again now",
  },
  "pt-br": {
    "boot.loadingTitle": "Carregando…",
    "boot.loadingMessage": "Iniciando a aplicação.",
    "boot.errorTitle": "Aplicação indisponível",
    "boot.errorMessage":
      "A aplicação está iniciando ou temporariamente indisponível. Normalmente isso se resolve sozinho em alguns instantes.",
    "boot.retrying": "Reconectando automaticamente…",
    "boot.retryNow": "Tentar novamente",
  },
};

export default boot;
