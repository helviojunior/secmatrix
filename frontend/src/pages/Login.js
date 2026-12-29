import React, { useState, useRef, useCallback, useEffect } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { Eye, EyeOff, Check, X } from "lucide-react";
import { Card, CardHeader, CardContent, CardFooter } from "components/ui/card";
import { Button } from "components/ui/button";
import { Input } from "components/ui/input";
import { Label } from "components/ui/label";
import { useAuth } from "contexts/AuthContext";
import { useI18n } from "i18n";
import api from "lib/api";
import { setToken } from "lib/api";

function EmailStep({ email, setEmail, onSubmit, loading, error, oidcEnabled, oidcIsMicrosoft }) {
  const { t } = useI18n();
  return (
    <div className="animate-fade-in">
      <CardHeader className="text-center pb-2">
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">
          {t("login.headline")}
        </h1>
        <p className="text-sm text-gray-500 mt-2">
          {t("login.emailSubtitle")}
        </p>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="email" className="text-gray-700">{t("common.email")}</Label>
            <Input
              id="email"
              type="email"
              placeholder={t("login.emailPlaceholder")}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              error={!!error}
              required
              autoFocus
              autoComplete="email"
              className="bg-white text-gray-900 border-gray-300 placeholder:text-gray-400 focus-visible:ring-blue-500"
            />
            {error && (
              <p className="text-xs text-red-500 mt-1">{error}</p>
            )}
          </div>
          <Button type="submit" className="w-full" size="lg" loading={loading}>
            {t("login.continue")}
          </Button>
        </form>
        {oidcEnabled && (
          <div className="mt-4">
            <div className="flex items-center gap-2 my-3">
              <div className="flex-1 h-px bg-slate-200"></div>
              <span className="text-xs text-slate-400 uppercase">{t("login.or")}</span>
              <div className="flex-1 h-px bg-slate-200"></div>
            </div>
            <a
              href="/oidc/login"
              className="w-full inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg bg-white border border-slate-300 px-3.5 py-2.5 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 transition-colors duration-150"
            >
              {oidcIsMicrosoft ? (
                <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 23 23" aria-hidden="true">
                  <rect x="1" y="1" width="10" height="10" fill="#F25022" />
                  <rect x="12" y="1" width="10" height="10" fill="#7FBA00" />
                  <rect x="1" y="12" width="10" height="10" fill="#00A4EF" />
                  <rect x="12" y="12" width="10" height="10" fill="#FFB900" />
                </svg>
              ) : (
                <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4" />
                  <polyline points="10 17 15 12 10 7" />
                  <line x1="15" y1="12" x2="3" y2="12" />
                </svg>
              )}
              {oidcIsMicrosoft ? t("login.office365") : t("login.sso")}
            </a>
          </div>
        )}
      </CardContent>
    </div>
  );
}

function MfaStep({ code, setCode, onSubmit, onBack, loading, error }) {
  const { t } = useI18n();
  const inputRefs = useRef([]);
  const autoSubmitRef = useRef(false);

  useEffect(() => {
    if (inputRefs.current[0]) {
      inputRefs.current[0].focus();
    }
  }, []);

  useEffect(() => {
    if (code.every((d) => d !== "") && !autoSubmitRef.current && !loading) {
      autoSubmitRef.current = true;
      onSubmit(code.join(""));
    }
    if (code.some((d) => d === "")) {
      autoSubmitRef.current = false;
    }
  }, [code, onSubmit, loading]);

  const handleChange = useCallback(
    (index, value) => {
      if (!/^\d*$/.test(value)) return;
      const newCode = [...code];
      newCode[index] = value.slice(-1);
      setCode(newCode);
      if (value && index < 5) {
        inputRefs.current[index + 1]?.focus();
      }
    },
    [code, setCode]
  );

  const handleKeyDown = useCallback(
    (index, e) => {
      if (e.key === "Backspace" && !code[index] && index > 0) {
        inputRefs.current[index - 1]?.focus();
      }
    },
    [code]
  );

  const handlePaste = useCallback(
    (e) => {
      e.preventDefault();
      const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, 6);
      if (pasted.length > 0) {
        const newCode = [...code];
        for (let i = 0; i < pasted.length && i < 6; i++) {
          newCode[i] = pasted[i];
        }
        setCode(newCode);
        const focusIndex = Math.min(pasted.length, 5);
        inputRefs.current[focusIndex]?.focus();
      }
    },
    [code, setCode]
  );

  return (
    <div className="animate-fade-in">
      <CardHeader className="text-center pb-2">
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">
          {t("login.headline")}
        </h1>
        <p className="text-sm text-gray-500 mt-2">
          {t("login.mfaSubtitle")}
        </p>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-2">
            <div className="flex justify-center gap-2 sm:gap-3" onPaste={handlePaste}>
              {[0, 1, 2, 3, 4, 5].map((index) => (
                <input
                  key={index}
                  ref={(el) => (inputRefs.current[index] = el)}
                  type="text"
                  inputMode="numeric"
                  maxLength={1}
                  value={code[index]}
                  onChange={(e) => handleChange(index, e.target.value)}
                  onKeyDown={(e) => handleKeyDown(index, e)}
                  className={`w-10 h-12 sm:w-12 sm:h-14 text-center text-lg sm:text-xl font-semibold text-gray-900 rounded-lg border transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 ${
                    error
                      ? "border-red-400 bg-red-50"
                      : code[index]
                      ? "border-blue-400 bg-white"
                      : "border-gray-200 bg-gray-100"
                  }`}
                  autoComplete="one-time-code"
                />
              ))}
            </div>
            {error && (
              <p className="text-xs text-red-500 text-center mt-2">{error}</p>
            )}
          </div>
          <Button type="submit" className="w-full" size="lg" loading={loading}>
            {t("login.validateCode")}
          </Button>
        </form>
      </CardContent>
      <CardFooter className="flex-col items-center gap-3">
        <button
          type="button"
          onClick={onBack}
          className="text-sm text-gray-500 hover:text-gray-900 transition-colors"
        >
          {t("login.back")}
        </button>
        <p className="text-xs text-gray-500">
          {t("login.mfaTrouble")}{" "}
          <button
            type="button"
            className="text-blue-600 hover:underline font-medium"
            onClick={onBack}
          >
            {t("login.tryAgain")}
          </button>
        </p>
      </CardFooter>
    </div>
  );
}

function PasswordStep({ password, setPassword, onSubmit, onBack, loading, error }) {
  const { t } = useI18n();
  const [showPassword, setShowPassword] = useState(false);

  return (
    <div className="animate-fade-in">
      <CardHeader className="text-center pb-2">
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">
          {t("login.headline")}
        </h1>
        <p className="text-sm text-gray-500 mt-2">
          {t("login.passwordSubtitle")}
        </p>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="password" className="text-gray-700">{t("common.password")}</Label>
            <div className="relative">
              <Input
                id="password"
                type={showPassword ? "text" : "password"}
                placeholder={t("login.passwordPlaceholder")}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                error={!!error}
                required
                autoFocus
                autoComplete="current-password"
                className="pr-10 bg-white text-gray-900 border-gray-300 placeholder:text-gray-400 focus-visible:ring-blue-500"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-900 transition-colors"
                tabIndex={-1}
              >
                {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            {error && <p className="text-xs text-red-500 mt-1">{error}</p>}
          </div>
          <Button type="submit" className="w-full" size="lg" loading={loading}>
            {t("login.signIn")}
          </Button>
        </form>
      </CardContent>
      <CardFooter className="justify-center">
        <button
          type="button"
          onClick={onBack}
          className="text-sm text-gray-500 hover:text-gray-900 transition-colors"
        >
          {t("login.back")}
        </button>
      </CardFooter>
    </div>
  );
}

function ChangePasswordStep({ tempToken, onSuccess }) {
  const { t } = useI18n();
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errors, setErrors] = useState([]);

  // Inline password strength checks
  const checks = [
    { label: t("login.check.minLength"), ok: newPassword.length >= 8 },
    { label: t("login.check.upper"), ok: /[A-Z]/.test(newPassword) },
    { label: t("login.check.lower"), ok: /[a-z]/.test(newPassword) },
    { label: t("login.check.special"), ok: /[^a-zA-Z0-9]/.test(newPassword) },
    { label: t("login.check.match"), ok: newPassword && newPassword === confirmPassword },
  ];

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrors([]);

    if (newPassword !== confirmPassword) {
      setErrors([t("login.passwordsDontMatch")]);
      return;
    }

    setLoading(true);
    try {
      const res = await api.post(
        "/api/auth/change-password/",
        { new_password: newPassword, confirm_password: confirmPassword },
        { headers: { Authorization: `Bearer ${tempToken}` } }
      );
      onSuccess(res.data);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (Array.isArray(detail)) {
        setErrors(detail);
      } else if (typeof detail === "string") {
        setErrors([detail]);
      } else {
        setErrors([t("login.changePasswordError")]);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="animate-fade-in">
      <CardHeader className="text-center pb-2">
        <h1 className="text-2xl font-bold tracking-tight text-gray-900">
          {t("login.changePasswordTitle")}
        </h1>
        <p className="text-sm text-gray-500 mt-2">
          {t("login.changePasswordSubtitle")}
        </p>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="new-password" className="text-gray-700">{t("login.newPassword")}</Label>
            <div className="relative">
              <Input
                id="new-password"
                type={showNew ? "text" : "password"}
                placeholder={t("login.newPasswordPlaceholder")}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                autoFocus
                autoComplete="new-password"
                className="pr-10 bg-white text-gray-900 border-gray-300 placeholder:text-gray-400 focus-visible:ring-blue-500"
              />
              <button
                type="button"
                onClick={() => setShowNew(!showNew)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-900 transition-colors"
                tabIndex={-1}
              >
                {showNew ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="confirm-password" className="text-gray-700">{t("login.confirmNewPassword")}</Label>
            <div className="relative">
              <Input
                id="confirm-password"
                type={showConfirm ? "text" : "password"}
                placeholder={t("login.confirmNewPasswordPlaceholder")}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                autoComplete="new-password"
                className="pr-10 bg-white text-gray-900 border-gray-300 placeholder:text-gray-400 focus-visible:ring-blue-500"
              />
              <button
                type="button"
                onClick={() => setShowConfirm(!showConfirm)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-900 transition-colors"
                tabIndex={-1}
              >
                {showConfirm ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {/* Password strength indicators */}
          {newPassword && (
            <div className="space-y-1.5 pt-1">
              {checks.map((check, i) => (
                <div key={i} className="flex items-center gap-2 text-xs">
                  {check.ok ? (
                    <Check className="h-3.5 w-3.5 text-emerald-500" />
                  ) : (
                    <X className="h-3.5 w-3.5 text-gray-300" />
                  )}
                  <span className={check.ok ? "text-emerald-500" : "text-gray-400"}>
                    {check.label}
                  </span>
                </div>
              ))}
            </div>
          )}

          {errors.length > 0 && (
            <div className="space-y-1 pt-1">
              {errors.map((err, i) => (
                <p key={i} className="text-xs text-red-500">{err}</p>
              ))}
            </div>
          )}

          <Button type="submit" className="w-full" size="lg" loading={loading}>
            {t("login.changePasswordButton")}
          </Button>
        </form>
      </CardContent>
    </div>
  );
}

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, loginUser } = useAuth();
  // Where to go after a successful login: the page the user originally tried to
  // open (set by AppLayout when it redirected here), falling back to /dashboard.
  const redirectTo = location.state?.from?.pathname
    ? `${location.state.from.pathname}${location.state.from.search || ""}${location.state.from.hash || ""}`
    : "/dashboard";
  const { t, adoptSystemDefault } = useI18n();
  const [step, setStep] = useState(1);
  const [email, setEmail] = useState("");
  const [mfaCode, setMfaCode] = useState(["", "", "", "", "", ""]);
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // For change password flow
  const [mustChangePassword, setMustChangePassword] = useState(false);
  const [tempToken, setTempToken] = useState(null);
  const [oidcEnabled, setOidcEnabled] = useState(false);
  const [oidcIsMicrosoft, setOidcIsMicrosoft] = useState(false);

  useEffect(() => {
    if (user) navigate(redirectTo, { replace: true });
  }, [user, navigate, redirectTo]);

  useEffect(() => {
    api.get("/api/auth/config/")
      .then((res) => {
        setOidcEnabled(!!res.data?.oidc_enabled);
        setOidcIsMicrosoft(!!res.data?.oidc_is_microsoft);
        // Último degrau da detecção de idioma (só aplica se nem cookie nem
        // navegador responderam — ver lib/language.js).
        adoptSystemDefault(res.data?.default_language);
      })
      .catch(() => {});
  }, [adoptSystemDefault]);

  const handleEmailSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const res = await api.post("/api/auth/email/", { email });
      // Só avança (MFA ou, com skip_mfa, direto para a senha) quando o passo de
      // e-mail realmente registrou o e-mail na sessão. Se falhar, mostramos o
      // erro aqui mesmo em vez de seguir para o MFA e cair em "Sessão inválida".
      if (res.data?.skip_mfa) {
        setStep(3);
      } else if (step === 1) {
        setStep(2);
      }
    } catch (err) {
      const message =
        err.response?.data?.email?.[0] ||
        err.response?.data?.detail ||
        t("login.invalidEmail");
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handleMfaSubmit = async (codeOrEvent) => {
    let codeString;
    if (typeof codeOrEvent === "string") {
      codeString = codeOrEvent;
    } else {
      codeOrEvent.preventDefault();
      codeString = mfaCode.join("");
    }

    if (codeString.length !== 6) {
      setError(t("login.enterFullCode"));
      return;
    }

    setError("");
    setLoading(true);

    try {
      await api.post("/api/auth/mfa/", { code: codeString });
      setStep(3);
    } catch (err) {
      const message =
        err.response?.data?.detail ||
        err.response?.data?.error ||
        t("login.invalidCodeRetry");
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const response = await api.post("/api/auth/password/", { password });

      if (response.data?.must_change_password) {
        // User must change password — show change password form
        setTempToken(response.data.token);
        setMustChangePassword(true);
        setLoading(false);
        return;
      }

      if (response.data?.user && response.data?.token) {
        loginUser(response.data.user, response.data.token);
      }
      navigate(redirectTo);
    } catch (err) {
      const message =
        err.response?.data?.detail ||
        err.response?.data?.error ||
        t("login.wrongPasswordRetry");
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handlePasswordChanged = (data) => {
    if (data?.user && data?.token) {
      loginUser(data.user, data.token);
    }
    navigate(redirectTo);
  };

  const goToStep = (targetStep) => {
    setError("");
    if (targetStep < step) {
      if (targetStep <= 2) setPassword("");
      if (targetStep <= 1) setMfaCode(["", "", "", "", "", ""]);
    }
    setStep(targetStep);
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#f5f5f7] px-4 py-8 login-page">
      <div className="w-full max-w-[420px]">
        <Card className="shadow-lg border-0 bg-white rounded-2xl">
          {mustChangePassword ? (
            <ChangePasswordStep
              tempToken={tempToken}
              onSuccess={handlePasswordChanged}
            />
          ) : (
            <>
              {step === 1 && (
                <EmailStep
                  email={email}
                  setEmail={setEmail}
                  onSubmit={handleEmailSubmit}
                  loading={loading}
                  error={error}
                  oidcEnabled={oidcEnabled}
                  oidcIsMicrosoft={oidcIsMicrosoft}
                />
              )}
              {step === 2 && (
                <MfaStep
                  code={mfaCode}
                  setCode={setMfaCode}
                  onSubmit={handleMfaSubmit}
                  onBack={() => goToStep(1)}
                  loading={loading}
                  error={error}
                />
              )}
              {step === 3 && (
                <PasswordStep
                  password={password}
                  setPassword={setPassword}
                  onSubmit={handlePasswordSubmit}
                  onBack={() => goToStep(2)}
                  loading={loading}
                  error={error}
                />
              )}
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
