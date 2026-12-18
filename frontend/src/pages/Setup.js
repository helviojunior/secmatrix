import React, { useState, useEffect, useRef, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { Eye, EyeOff, Check, X, RefreshCw, Loader2, AlertTriangle, CheckCircle2 } from "lucide-react";
import { Button } from "components/ui/button";
import { Input } from "components/ui/input";
import { Label } from "components/ui/label";
import { useAuth } from "contexts/AuthContext";
import { useI18n } from "i18n";
import api from "lib/api";

const SETUP_LOGO = "/brand/setup_logo.png";

// Segmented 6-digit code input, mirroring the login MFA step.
function CodeInput({ code, setCode, error }) {
  const inputRefs = useRef([]);

  const handleChange = useCallback(
    (index, value) => {
      if (!/^\d*$/.test(value)) return;
      const next = [...code];
      next[index] = value.slice(-1);
      setCode(next);
      if (value && index < 5) inputRefs.current[index + 1]?.focus();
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
      if (!pasted) return;
      const next = [...code];
      for (let i = 0; i < pasted.length && i < 6; i++) next[i] = pasted[i];
      setCode(next);
      inputRefs.current[Math.min(pasted.length, 5)]?.focus();
    },
    [code, setCode]
  );

  return (
    <div className="flex gap-2 w-full" onPaste={handlePaste}>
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
          className={`flex-1 min-w-0 h-12 text-center text-lg font-semibold text-gray-900 rounded-lg border transition-colors focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 ${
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
  );
}

// Reference-data ingestion progress (post-password phase of /setup). Renders
// one card per step with its stage chips (download/fetch/parsing/mapping/
// creating) driven entirely by the backend state.
function IngestProgress({ state, t, onContinue, onRetry }) {
  const steps = state?.steps || [];
  const done = !!state?.done;
  const error = state?.error;

  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight text-gray-900">
        {t("setup.ingest.title")}
      </h1>
      <p className="text-sm text-gray-500 mt-2">{t("setup.ingest.subtitle")}</p>
      {!done && (
        <p className="text-xs text-gray-400 mt-1">{t("setup.ingest.eta")}</p>
      )}

      {!done && (
        <div className="mt-5 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5">
          <AlertTriangle className="h-4 w-4 text-amber-500 mt-0.5 shrink-0" />
          <p className="text-xs text-amber-700">{t("setup.ingest.warning")}</p>
        </div>
      )}

      <div className="mt-6 space-y-3">
        {steps.map((step) => {
          const isRunning = step.status === "running";
          const isDone = step.status === "done";
          const isErr = step.status === "error";
          const stagesDone = step.stages_done || [];
          return (
            <div key={step.key} className="rounded-xl border border-gray-100 p-4">
              <div className="flex items-center gap-2.5">
                {isDone ? (
                  <CheckCircle2 className="h-5 w-5 text-emerald-500 shrink-0" />
                ) : isErr ? (
                  <AlertTriangle className="h-5 w-5 text-red-500 shrink-0" />
                ) : isRunning ? (
                  <Loader2 className="h-5 w-5 text-blue-600 animate-spin shrink-0" />
                ) : (
                  <div className="h-5 w-5 rounded-full border-2 border-gray-200 shrink-0" />
                )}
                <span
                  className={`text-sm font-semibold ${
                    isDone
                      ? "text-gray-900"
                      : isErr
                      ? "text-red-600"
                      : isRunning
                      ? "text-gray-900"
                      : "text-gray-400"
                  }`}
                >
                  {t(`setup.ingest.step.${step.key}`)}
                </span>
              </div>

              {(isRunning || isDone) && (step.stages || []).length > 0 && (
                <div className="mt-2.5 ml-7 flex flex-wrap gap-x-3 gap-y-1">
                  {step.stages.map((stg) => {
                    const stageDone = isDone || stagesDone.includes(stg);
                    const stageActive = step.stage === stg;
                    return (
                      <span
                        key={stg}
                        className={`inline-flex items-center gap-1 text-[11px] ${
                          stageActive
                            ? "text-blue-600 font-medium"
                            : stageDone
                            ? "text-emerald-500"
                            : "text-gray-300"
                        }`}
                      >
                        {stageActive ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : stageDone ? (
                          <Check className="h-3 w-3" />
                        ) : (
                          <span className="h-3 w-3 inline-block" />
                        )}
                        {t(`setup.ingest.stage.${stg}`)}
                      </span>
                    );
                  })}
                </div>
              )}

              {isErr && step.error && (
                <p className="mt-2 ml-7 text-xs text-red-500 break-words">{step.error}</p>
              )}
            </div>
          );
        })}
      </div>

      {error && !done && (
        <div className="mt-5">
          <p className="text-sm text-red-600">{t("setup.ingest.error")}</p>
          <Button type="button" className="mt-3 w-full" size="lg" onClick={onRetry}>
            {t("setup.ingest.retry")}
          </Button>
        </div>
      )}

      {done && (
        <div className="mt-6">
          <div className="flex items-center gap-2 text-sm text-emerald-600">
            <CheckCircle2 className="h-4 w-4" />
            {t("setup.ingest.done")}
          </div>
          <Button type="button" className="mt-4 w-full" size="lg" onClick={onContinue}>
            {t("setup.ingest.continue")}
          </Button>
        </div>
      )}
    </div>
  );
}

export default function Setup({ onCompleted }) {
  const navigate = useNavigate();
  const { loginUser } = useAuth();
  const { t, adoptSystemDefault } = useI18n();

  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [mfaCode, setMfaCode] = useState(["", "", "", "", "", ""]);
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);

  const [qr, setQr] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [qrLoading, setQrLoading] = useState(true);
  const [loading, setLoading] = useState(false);
  // Password-policy checks returned by the API (null until the first blur of the
  // new-password field). Keeps the requirements list in sync with the REAL
  // effective policy instead of hard-coding "min 8".
  const [policyChecks, setPolicyChecks] = useState(null);
  // Per-field errors: { setup_token|new_password|confirm_password|mfa_code|general: [msg,...] }
  const [fieldErrors, setFieldErrors] = useState({});

  // Phase: "form" (set password + MFA) -> "ingest" (reference-data import).
  const [phase, setPhase] = useState("form");
  const [ingest, setIngest] = useState(null);
  const ingestTimer = useRef(null);

  const hasErr = (field) => !!fieldErrors[field]?.length;
  const borderCls = (field) =>
    hasErr(field)
      ? "border-red-500 focus-visible:ring-red-500"
      : "border-gray-300 focus-visible:ring-blue-500";
  const FieldError = ({ field }) =>
    hasErr(field) ? (
      <div className="space-y-0.5">
        {fieldErrors[field].map((m, i) => (
          <p key={i} className="text-xs text-red-500">{m}</p>
        ))}
      </div>
    ) : null;

  // Adopt the system default language for the pre-auth screen.
  useEffect(() => {
    api.get("/api/auth/config/")
      .then((res) => adoptSystemDefault(res.data?.default_language))
      .catch(() => {});
  }, [adoptSystemDefault]);

  // Fetch a fresh MFA secret + QR on every load/refresh of this screen.
  const loadQr = useCallback(() => {
    setQrLoading(true);
    api.get("/api/setup/")
      .then((res) => {
        setQr(res.data?.otp_qr || "");
        setAdminEmail(res.data?.email || "");
      })
      .catch((err) => {
        // Setup already completed (or no admin) -> leave the first-boot flow.
        if (err.response?.status === 403) navigate("/login", { replace: true });
      })
      .finally(() => setQrLoading(false));
  }, [navigate]);

  useEffect(() => {
    loadQr();
  }, [loadQr]);

  // Ask the backend to evaluate the password against the real effective policy
  // when the field loses focus. The QR/MFA secret is untouched by this call.
  const checkPassword = useCallback(() => {
    if (!newPassword) {
      setPolicyChecks(null);
      return;
    }
    api.post("/api/setup/password-check/", { new_password: newPassword })
      .then((res) => setPolicyChecks(res.data?.checks || []))
      .catch((err) => {
        // Setup completed/denied meanwhile -> leave the first-boot flow.
        if (err.response?.status === 403) navigate("/login", { replace: true });
        // Otherwise keep the previously shown checks.
      });
  }, [newPassword, navigate]);

  // Kick off the reference-data ingestion and poll its progress until it is no
  // longer running. Safe to call again to retry after an error (the backend
  // re-runs idempotently and keeps progress).
  const runIngest = useCallback(() => {
    clearTimeout(ingestTimer.current);
    const poll = () => {
      api.get("/api/setup/ingest/")
        .then((r) => {
          setIngest(r.data);
          if (r.data?.running) ingestTimer.current = setTimeout(poll, 1200);
        })
        .catch(() => {
          ingestTimer.current = setTimeout(poll, 2000);
        });
    };
    api.post("/api/setup/ingest/")
      .then((r) => {
        setIngest(r.data);
        if (r.data?.running) ingestTimer.current = setTimeout(poll, 1200);
      })
      .catch(() => {
        ingestTimer.current = setTimeout(poll, 2000);
      });
  }, []);

  // Start ingestion when we enter the ingest phase; clean up the poll timer.
  useEffect(() => {
    if (phase !== "ingest") return undefined;
    runIngest();
    return () => clearTimeout(ingestTimer.current);
  }, [phase, runIngest]);

  // Warn the operator if they try to leave while the import is still running.
  useEffect(() => {
    if (phase !== "ingest") return undefined;
    const handler = (e) => {
      if (ingest && !ingest.done) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [phase, ingest]);

  // Leave the first-boot flow once everything is imported.
  const finishSetup = useCallback(() => {
    if (onCompleted) onCompleted();
    navigate("/dashboard", { replace: true });
  }, [onCompleted, navigate]);

  // Policy rules come from the API; the "passwords match" rule is client-side
  // (it compares two fields) and updates live.
  const checks = [
    ...(policyChecks || []),
    { label: t("setup.check.match"), ok: !!newPassword && newPassword === confirmPassword },
  ];

  const handleSubmit = async (e) => {
    e.preventDefault();

    // 1) Clear the placement/marking of errors from ALL fields first.
    setFieldErrors({});

    // 2) Proceed with the current steps: client-side checks, then submit.
    const errs = {};
    if (!token.trim()) errs.setup_token = [t("setup.tokenRequired")];
    if (newPassword !== confirmPassword) {
      errs.confirm_password = [t("setup.passwordsDontMatch")];
    }
    const code = mfaCode.join("");
    if (code.length !== 6) errs.mfa_code = [t("setup.enterFullCode")];

    // On every attempt, clear the MFA digits so they must be re-typed (the QR /
    // secret itself is unchanged — we only reset the typed code).
    setMfaCode(["", "", "", "", "", ""]);
    if (Object.keys(errs).length > 0) {
      setFieldErrors(errs);
      return;
    }

    setLoading(true);
    try {
      const res = await api.post("/api/setup/", {
        setup_token: token.trim(),
        new_password: newPassword,
        confirm_password: confirmPassword,
        mfa_code: code,
      });
      // Sign in (needed for the authenticated ingestion calls), but stay on the
      // first-boot flow: move to the reference-data import phase. We only leave
      // first-boot mode (onCompleted) once the import finishes, so this screen
      // stays mounted meanwhile.
      if (res.data?.user && res.data?.token) {
        await loginUser(res.data.user, res.data.token);
      }
      setPhase("ingest");
    } catch (err) {
      const data = err.response?.data || {};
      const detail = data.detail;
      const messages = Array.isArray(detail)
        ? detail
        : typeof detail === "string"
        ? [detail]
        : [t("setup.genericError")];
      // The backend tells us which field is at fault; fall back to a general box.
      setFieldErrors({ [data.field || "general"]: messages });
      // The in-session MFA secret survives a failed POST, so the QR the user
      // already scanned is still valid — don't mint a new one here. If setup
      // was completed/denied in the meantime, leave the flow.
      if (err.response?.status === 403) navigate("/login", { replace: true });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-white setup-page">
      {/* Left dark panel: the SecMatrix mark on concentric rings. */}
      <div className="hidden md:flex md:w-1/2 lg:w-[45%] max-w-[450px] bg-[#1f1f1f] items-center justify-center overflow-hidden">
        <img
          src={SETUP_LOGO}
          alt="SecMatrix"
          className="w-full h-auto select-none pointer-events-none"
          draggable={false}
        />
      </div>

      {/* Right form panel. */}
      <div className="flex-1 flex items-center justify-center px-6 py-10 overflow-y-auto">
        <div className="w-full max-w-[440px] -translate-y-5 animate-fade-in">
          {phase === "ingest" ? (
            <IngestProgress
              state={ingest}
              t={t}
              onContinue={finishSetup}
              onRetry={runIngest}
            />
          ) : (
          <>
          <h1 className="text-2xl font-bold tracking-tight text-gray-900">
            {t("setup.title")}
          </h1>
          <p className="text-sm text-gray-500 mt-2">{t("setup.subtitle")}</p>
          {adminEmail && (
            <p className="text-sm text-gray-500 mt-1">
              {t("setup.adminAccount")}{" "}
              <span className="font-semibold text-blue-600">{adminEmail}</span>
            </p>
          )}

          <form onSubmit={handleSubmit} className="space-y-5 mt-8">
            {/* Setup token */}
            <div className="space-y-2">
              <Label htmlFor="setup-token" className="text-gray-700">
                {t("setup.tokenLabel")}
              </Label>
              <Input
                id="setup-token"
                type="text"
                autoFocus
                autoComplete="off"
                spellCheck={false}
                placeholder={t("setup.tokenPlaceholder")}
                value={token}
                onChange={(e) => setToken(e.target.value)}
                error={hasErr("setup_token")}
                className={`bg-white text-gray-900 placeholder:text-gray-400 font-mono ${borderCls("setup_token")}`}
              />
              <p className="text-xs text-gray-400">{t("setup.tokenHint")}</p>
              <FieldError field="setup_token" />
            </div>

            {/* New password */}
            <div className="space-y-2">
              <Label htmlFor="new-password" className="text-gray-700">
                {t("setup.newPassword")}
              </Label>
              <div className="relative">
                <Input
                  id="new-password"
                  type={showNew ? "text" : "password"}
                  placeholder={t("setup.newPasswordPlaceholder")}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  onBlur={checkPassword}
                  autoComplete="new-password"
                  error={hasErr("new_password")}
                  className={`pr-10 bg-white text-gray-900 placeholder:text-gray-400 ${borderCls("new_password")}`}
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
              <FieldError field="new_password" />
            </div>

            {/* Confirm password */}
            <div className="space-y-2">
              <Label htmlFor="confirm-password" className="text-gray-700">
                {t("setup.confirmPassword")}
              </Label>
              <div className="relative">
                <Input
                  id="confirm-password"
                  type={showConfirm ? "text" : "password"}
                  placeholder={t("setup.confirmPasswordPlaceholder")}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  autoComplete="new-password"
                  error={hasErr("confirm_password")}
                  className={`pr-10 bg-white text-gray-900 placeholder:text-gray-400 ${borderCls("confirm_password")}`}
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
              <FieldError field="confirm_password" />
            </div>

            {/* Password strength */}
            {newPassword && (
              <div className="space-y-1.5">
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

            {/* MFA enrolment */}
            <div className="pt-2 border-t border-gray-100">
              <p className="text-sm font-semibold text-gray-900 mt-4">
                {t("setup.mfaTitle")}
              </p>
              <p className="text-xs text-gray-500 mt-1">{t("setup.mfaSubtitle")}</p>

              <div className="flex items-start gap-4 mt-4">
                <div className="shrink-0 w-32 h-32 rounded-xl border border-gray-200 bg-white p-2 flex items-center justify-center">
                  {qrLoading ? (
                    <span className="text-[11px] text-gray-400 text-center px-2">
                      {t("setup.loadingQr")}
                    </span>
                  ) : qr ? (
                    <img src={qr} alt="MFA QR" className="w-full h-full object-contain" />
                  ) : null}
                </div>
                <div className="flex-1 min-w-0 space-y-2">
                  <Label className="text-gray-700">{t("setup.mfaCode")}</Label>
                  <CodeInput code={mfaCode} setCode={setMfaCode} error={hasErr("mfa_code")} />
                  <FieldError field="mfa_code" />
                  <button
                    type="button"
                    onClick={loadQr}
                    className="inline-flex items-center gap-1.5 text-xs text-blue-600 hover:underline mt-1"
                  >
                    <RefreshCw className="h-3 w-3" />
                    {t("setup.reloadQr")}
                  </button>
                </div>
              </div>
            </div>

            <FieldError field="general" />

            <Button type="submit" className="w-full" size="lg" loading={loading}>
              {t("setup.submit")}
            </Button>
          </form>
          </>
          )}
        </div>
      </div>
    </div>
  );
}
