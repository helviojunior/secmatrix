import React, { useState, useEffect, useCallback } from "react";
import {
  KeyRound, ShieldAlert, Eye, EyeOff, Loader2, Copy, Check, RefreshCw,
} from "lucide-react";
import { Card, CardHeader, CardContent } from "components/ui/card";
import { Button } from "components/ui/button";
import { Input } from "components/ui/input";
import { Label } from "components/ui/label";
import { useI18n } from "i18n";
import api from "lib/api";

function ConfirmModal({ icon: Icon, iconBg, iconColor, title, message, confirmLabel, confirmVariant, onClose, onConfirm }) {
  const { t } = useI18n();
  const [loading, setLoading] = useState(false);
  const handleConfirm = async () => {
    setLoading(true);
    try { await onConfirm(); } finally { setLoading(false); }
  };
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div className="bg-card rounded-2xl shadow-xl w-full max-w-sm mx-4 animate-fade-in border border-border">
        <div className="p-6 text-center">
          <div className={`mx-auto w-12 h-12 rounded-full ${iconBg} flex items-center justify-center mb-4`}>
            <Icon className={`h-5 w-5 ${iconColor}`} />
          </div>
          <h2 className="text-lg font-semibold mb-2">{title}</h2>
          <p className="text-sm text-muted-foreground mb-6">{message}</p>
          <div className="flex justify-center gap-3">
            <Button variant="outline" onClick={onClose}>{t("common.cancel")}</Button>
            <Button variant={confirmVariant || "default"} onClick={handleConfirm} loading={loading}>
              {confirmLabel}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

function Toggle({ checked, onChange, label, description }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-border p-4">
      <div className="space-y-0.5">
        <Label>{label}</Label>
        {description && <p className="text-xs text-muted-foreground">{description}</p>}
      </div>
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${checked ? "bg-emerald-500" : "bg-muted"}`}
      >
        <span className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${checked ? "translate-x-6" : "translate-x-1"}`} />
      </button>
    </div>
  );
}

export default function UserSecurity({ userId, email }) {
  const { t } = useI18n();

  // Set password
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [forceChange, setForceChange] = useState(true);
  const [pwLoading, setPwLoading] = useState(false);
  const [pwError, setPwError] = useState("");
  const [pwSuccess, setPwSuccess] = useState("");

  // MFA
  const [mfa, setMfa] = useState(null);
  const [mfaLoading, setMfaLoading] = useState(true);
  const [mfaError, setMfaError] = useState("");
  const [copied, setCopied] = useState(false);
  const [showRegenConfirm, setShowRegenConfirm] = useState(false);
  const [mfaSuccess, setMfaSuccess] = useState("");

  const fetchMfa = useCallback(async () => {
    setMfaLoading(true);
    setMfaError("");
    try {
      const res = await api.get(`/api/users/${userId}/mfa/`);
      setMfa(res.data);
    } catch {
      setMfaError(t("users.mfaLoadError"));
    } finally {
      setMfaLoading(false);
    }
  }, [userId, t]);

  useEffect(() => { fetchMfa(); }, [fetchMfa]);

  const handleSetPassword = async (e) => {
    e.preventDefault();
    setPwError("");
    setPwSuccess("");

    if (!newPassword) { setPwError(t("users.pwRequiredField")); return; }
    if (newPassword !== confirmPassword) { setPwError(t("users.pwMismatch")); return; }

    setPwLoading(true);
    try {
      await api.post(`/api/users/${userId}/set-password/`, {
        password: newPassword,
        require_change: forceChange,
      });
      setPwSuccess(t("users.setPasswordSuccess"));
      setNewPassword("");
      setConfirmPassword("");
      setTimeout(() => setPwSuccess(""), 5000);
    } catch (err) {
      const detail = err.response?.data?.detail;
      if (Array.isArray(detail)) setPwError(detail.join(" "));
      else setPwError(detail || t("users.setPasswordError"));
    } finally {
      setPwLoading(false);
    }
  };

  const handleRegenerate = async () => {
    setMfaError("");
    setMfaSuccess("");
    try {
      const res = await api.post(`/api/users/${userId}/mfa/regenerate/`);
      setMfa(res.data);
      setShowRegenConfirm(false);
      setMfaSuccess(t("users.mfaRegenerateSuccess"));
      setTimeout(() => setMfaSuccess(""), 5000);
    } catch {
      setShowRegenConfirm(false);
      setMfaError(t("users.mfaRegenerateError"));
    }
  };

  const handleCopy = (text) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-6">
      {/* Set password */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <KeyRound className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-lg font-semibold">{t("users.setPasswordTitle")}</h2>
          </div>
          <p className="text-xs text-muted-foreground mt-1">{t("users.setPasswordDesc")}</p>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSetPassword} className="space-y-4 max-w-lg">
            <div className="space-y-2">
              <Label htmlFor="set-new-pw">{t("users.newPasswordLabel")}</Label>
              <div className="relative">
                <Input
                  id="set-new-pw"
                  type={showPw ? "text" : "password"}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  autoComplete="new-password"
                />
                <button
                  type="button"
                  onClick={() => setShowPw(!showPw)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                >
                  {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="set-confirm-pw">{t("users.confirmPasswordLabel")}</Label>
              <Input
                id="set-confirm-pw"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                autoComplete="new-password"
              />
            </div>

            <Toggle
              checked={forceChange}
              onChange={setForceChange}
              label={t("users.forceChange")}
              description={t("users.forceChangeDesc")}
            />

            {pwError && <p className="text-sm text-red-500">{pwError}</p>}
            {pwSuccess && <p className="text-sm text-emerald-500">{pwSuccess}</p>}

            <div className="flex justify-end pt-2">
              <Button type="submit" disabled={pwLoading}>
                {pwLoading && <Loader2 className="h-4 w-4 animate-spin mr-2" />}
                {t("users.setPasswordBtn")}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* MFA */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="h-5 w-5 text-muted-foreground" />
              <h2 className="text-lg font-semibold">{t("users.mfaTitle")}</h2>
            </div>
            <Button variant="outline" size="sm" onClick={() => setShowRegenConfirm(true)}>
              <RefreshCw className="h-4 w-4 mr-2" />
              {t("users.mfaRegenerate")}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground mt-1">{t("users.mfaDesc")}</p>
        </CardHeader>
        <CardContent>
          {mfaSuccess && <p className="text-sm text-emerald-500 mb-4">{mfaSuccess}</p>}
          {mfaLoading ? (
            <div className="flex justify-center py-8">
              <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-primary" />
            </div>
          ) : mfaError ? (
            <p className="text-sm text-red-500">{mfaError}</p>
          ) : mfa ? (
            <div className="flex flex-col sm:flex-row items-center sm:items-start gap-6">
              <img
                src={mfa.qr_png}
                alt="MFA QR Code"
                className="w-44 h-44 rounded-lg border border-border bg-white p-2 shrink-0"
              />
              <div className="flex-1 w-full space-y-3">
                <p className="text-sm text-muted-foreground">{t("users.mfaScan")}</p>
                <div className="space-y-1.5">
                  <Label>{t("users.mfaSecret")}</Label>
                  <div className="flex items-center gap-2">
                    <code className="flex-1 px-3 py-2 rounded bg-muted border border-border font-mono text-xs break-all">
                      {mfa.otp_key}
                    </code>
                    <Button variant="outline" size="sm" onClick={() => handleCopy(mfa.otp_key)}>
                      {copied ? <Check className="h-4 w-4 text-emerald-500" /> : <Copy className="h-4 w-4" />}
                    </Button>
                  </div>
                </div>
                <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
                  <ShieldAlert className="h-4 w-4 text-amber-500 shrink-0 mt-0.5" />
                  <p className="text-xs text-amber-500">{t("users.mfaSensitive")}</p>
                </div>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {showRegenConfirm && (
        <ConfirmModal
          icon={RefreshCw}
          iconBg="bg-amber-100 dark:bg-amber-900/30"
          iconColor="text-amber-600 dark:text-amber-400"
          title={t("users.mfaRegenerateTitle")}
          message={<>{t("users.mfaRegenerateConfirmPrefix")}<strong>{email}</strong>{t("users.mfaRegenerateConfirmSuffix")}</>}
          confirmLabel={t("users.mfaRegenerate")}
          confirmVariant="destructive"
          onClose={() => setShowRegenConfirm(false)}
          onConfirm={handleRegenerate}
        />
      )}
    </div>
  );
}
