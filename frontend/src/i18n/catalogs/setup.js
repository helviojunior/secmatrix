// Catálogo: tela de configuração inicial (/setup) — primeiro boot, antes de o
// super-admin ter senha. Define senha inicial + MFA usando o setup token.
const setup = {
  en: {
    "setup.title": "Set initial password",
    "setup.subtitle":
      "First boot: set the administrator password and enrol MFA to finish setting up.",
    "setup.tokenLabel": "Setup token",
    "setup.tokenPlaceholder": "Paste the token from the application logs",
    "setup.tokenHint":
      "Printed once per boot in the backend logs: “Setup token for the /setup page: …”.",
    "setup.newPassword": "New password",
    "setup.newPasswordPlaceholder": "Enter the new password",
    "setup.confirmPassword": "Confirm password",
    "setup.confirmPasswordPlaceholder": "Confirm the new password",
    "setup.mfaTitle": "Multi-factor authentication",
    "setup.mfaSubtitle":
      "Scan the QR code with your authenticator app, then enter the 6-digit code.",
    "setup.mfaCode": "Authentication code",
    "setup.submit": "Set password and sign in",
    "setup.loadingQr": "Loading QR code…",
    "setup.reloadQr": "Reload QR code",
    "setup.genericError": "Could not complete setup. Please try again.",
    "setup.enterFullCode": "Enter the full 6-digit code.",
    "setup.tokenRequired": "Enter the setup token.",
    "setup.passwordsDontMatch": "The passwords do not match.",
    "setup.check.minLength": "At least 8 characters",
    "setup.check.upper": "Uppercase letter",
    "setup.check.lower": "Lowercase letter",
    "setup.check.special": "Special character",
    "setup.check.match": "Passwords match",
  },
  "pt-br": {
    "setup.title": "Definir senha inicial",
    "setup.subtitle":
      "Primeiro acesso: defina a senha do administrador e configure o MFA para concluir a instalação.",
    "setup.tokenLabel": "Setup token",
    "setup.tokenPlaceholder": "Cole o token exibido nos logs da aplicação",
    "setup.tokenHint":
      "Impresso uma vez a cada boot nos logs do backend: “Setup token for the /setup page: …”.",
    "setup.newPassword": "Nova senha",
    "setup.newPasswordPlaceholder": "Digite a nova senha",
    "setup.confirmPassword": "Confirmar senha",
    "setup.confirmPasswordPlaceholder": "Confirme a nova senha",
    "setup.mfaTitle": "Autenticação multifator",
    "setup.mfaSubtitle":
      "Escaneie o QR code com seu app autenticador e informe o código de 6 dígitos.",
    "setup.mfaCode": "Código de autenticação",
    "setup.submit": "Definir senha e entrar",
    "setup.loadingQr": "Carregando QR code…",
    "setup.reloadQr": "Recarregar QR code",
    "setup.genericError": "Não foi possível concluir a configuração. Tente novamente.",
    "setup.enterFullCode": "Digite o código completo de 6 dígitos.",
    "setup.tokenRequired": "Informe o setup token.",
    "setup.passwordsDontMatch": "As senhas não coincidem.",
    "setup.check.minLength": "Mínimo 8 caracteres",
    "setup.check.upper": "Letra maiúscula",
    "setup.check.lower": "Letra minúscula",
    "setup.check.special": "Caractere especial",
    "setup.check.match": "Senhas coincidem",
  },
};

export default setup;
