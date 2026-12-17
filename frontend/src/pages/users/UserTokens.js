import React, { useState, useEffect, useCallback } from "react";
import {
  Key, Plus, Trash2, Copy, Check, Loader2, AlertTriangle, Ban, RotateCcw,
} from "lucide-react";
import { Card, CardHeader, CardContent } from "components/ui/card";
import { Button } from "components/ui/button";
import { Input } from "components/ui/input";
import { DateTimeInput } from "components/ui/DateTimeInput";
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

export default function UserTokens({ userId, clientId }) {
  const { t, fmtDate, fmtDateTime } = useI18n();

  const [tokens, setTokens] = useState([]);
  const [tokensLoading, setTokensLoading] = useState(true);
  const [newTokenName, setNewTokenName] = useState("");
  const [newTokenAccess, setNewTokenAccess] = useState("read");
  const [newTokenExpiry, setNewTokenExpiry] = useState("");
  const [creatingToken, setCreatingToken] = useState(false);
  const [tokenError, setTokenError] = useState("");
  const [createdToken, setCreatedToken] = useState(null);
  const [copied, setCopied] = useState(false);
  const [deletingToken, setDeletingToken] = useState(null);

  const fetchTokens = useCallback(async () => {
    setTokensLoading(true);
    try {
      const res = await api.get(`/api/users/${userId}/tokens/`);
      setTokens(res.data);
    } catch { /* ignore */ }
    finally { setTokensLoading(false); }
  }, [userId]);

  useEffect(() => { fetchTokens(); }, [fetchTokens]);

  const handleCreateToken = async (e) => {
    e.preventDefault();
    setTokenError("");
    setCreatedToken(null);

    if (!newTokenName.trim()) { setTokenError(t("users.tokenNameRequired")); return; }
    if (!newTokenExpiry) { setTokenError(t("users.tokenExpiryRequired")); return; }

    setCreatingToken(true);
    try {
      const res = await api.post(`/api/users/${userId}/tokens/`, {
        name: newTokenName.trim(),
        access: newTokenAccess,
        expires_at: new Date(newTokenExpiry + "T23:59:59").toISOString(),
      });
      setCreatedToken(res.data);
      setNewTokenName("");
      setNewTokenAccess("read");
      setNewTokenExpiry("");
      fetchTokens();
    } catch (err) {
      setTokenError(err.response?.data?.detail || t("users.createTokenError"));
    } finally {
      setCreatingToken(false);
    }
  };

  const handleSetRevoked = async (tok, revoked) => {
    try {
      await api.put(`/api/users/${userId}/tokens/${tok.id}/`, { revoked });
      fetchTokens();
    } catch { /* ignore */ }
  };

  const handleDeleteToken = async (tokenId) => {
    try {
      await api.delete(`/api/users/${userId}/tokens/${tokenId}/`);
      setDeletingToken(null);
      fetchTokens();
    } catch { /* ignore */ }
  };

  const handleCopy = (text) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-6">
      {/* Create Token */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Plus className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-lg font-semibold">{t("profile.newToken")}</h2>
          </div>
          <p className="text-xs text-muted-foreground mt-1">{t("users.tokensDesc")}</p>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreateToken} className="space-y-4 max-w-lg">
            <div className="space-y-2">
              <Label htmlFor="admin-token-name">{t("common.name")}</Label>
              <Input
                id="admin-token-name"
                value={newTokenName}
                onChange={(e) => setNewTokenName(e.target.value)}
                placeholder={t("profile.tokenNamePlaceholder")}
              />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="admin-token-access">{t("profile.permission")}</Label>
                <select
                  id="admin-token-access"
                  value={newTokenAccess}
                  onChange={(e) => setNewTokenAccess(e.target.value)}
                  className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring"
                >
                  <option value="read">{t("profile.accessRead")}</option>
                  <option value="write">{t("profile.accessWrite")}</option>
                </select>
              </div>
              <div className="space-y-2">
                <Label htmlFor="admin-token-expiry">{t("profile.validity")}</Label>
                <DateTimeInput
                  id="admin-token-expiry"
                  type="date"
                  value={newTokenExpiry}
                  onChange={(e) => setNewTokenExpiry(e.target.value)}
                  min={new Date().toISOString().split("T")[0]}
                />
              </div>
            </div>

            {tokenError && <p className="text-sm text-red-500">{tokenError}</p>}

            <div className="flex justify-end">
              <Button type="submit" disabled={creatingToken}>
                {creatingToken && <Loader2 className="h-4 w-4 animate-spin mr-2" />}
                {t("profile.createToken")}
              </Button>
            </div>
          </form>

          {createdToken && (
            <div className="mt-4 p-4 rounded-lg border border-amber-500/30 bg-amber-500/5">
              <div className="flex items-start gap-2 mb-3">
                <AlertTriangle className="h-5 w-5 text-amber-500 shrink-0 mt-0.5" />
                <div>
                  <p className="text-sm font-semibold text-amber-500">{t("profile.tokenCopyWarning")}</p>
                  <p className="text-xs text-muted-foreground mt-1">
                    {t("users.clientId")}: <code className="px-1 py-0.5 rounded bg-muted text-xs font-mono">{clientId}</code>
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <code className="flex-1 px-3 py-2 rounded bg-muted border border-border font-mono text-xs break-all">
                  {createdToken.token}
                </code>
                <Button variant="outline" size="sm" onClick={() => handleCopy(createdToken.token)}>
                  {copied ? <Check className="h-4 w-4 text-emerald-500" /> : <Copy className="h-4 w-4" />}
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Token List */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Key className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-lg font-semibold">{t("profile.registeredTokens")}</h2>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            {t("users.clientId")}: <code className="px-1.5 py-0.5 rounded bg-muted border border-border font-mono text-xs">{clientId}</code>
          </p>
        </CardHeader>
        <CardContent className="p-0">
          {tokensLoading ? (
            <div className="flex justify-center py-8">
              <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-primary" />
            </div>
          ) : tokens.length === 0 ? (
            <div className="text-center py-8">
              <Key className="h-8 w-8 text-muted-foreground/40 mx-auto mb-2" />
              <p className="text-sm text-muted-foreground">{t("profile.noTokens")}</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border bg-muted/50">
                    <th className="text-left px-4 py-3 font-medium text-muted-foreground">{t("common.name")}</th>
                    <th className="text-left px-4 py-3 font-medium text-muted-foreground">{t("profile.token")}</th>
                    <th className="text-center px-4 py-3 font-medium text-muted-foreground">{t("profile.permission")}</th>
                    <th className="text-center px-4 py-3 font-medium text-muted-foreground">{t("profile.validity")}</th>
                    <th className="text-center px-4 py-3 font-medium text-muted-foreground">{t("common.status")}</th>
                    <th className="text-center px-4 py-3 font-medium text-muted-foreground">{t("profile.lastUsed")}</th>
                    <th className="text-right px-4 py-3 font-medium text-muted-foreground">{t("common.actions")}</th>
                  </tr>
                </thead>
                <tbody>
                  {tokens.map((tok) => {
                    const isRevoked = tok.revoked;
                    const isExpired = tok.is_expired;
                    const isActive = !isRevoked && !isExpired;
                    return (
                      <tr key={tok.id} className="border-b border-border last:border-0 hover:bg-muted/30">
                        <td className="px-4 py-3 font-medium">{tok.name}</td>
                        <td className="px-4 py-3 text-muted-foreground font-mono text-xs">{tok.token_prefix}...</td>
                        <td className="px-4 py-3 text-center">
                          <span className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded ${
                            tok.access === "write"
                              ? "bg-amber-500/10 text-amber-400 border border-amber-500/30"
                              : "bg-blue-500/10 text-blue-400 border border-blue-500/30"
                          }`}>
                            {tok.access === "write" ? t("profile.accessWriteShort") : t("profile.accessReadShort")}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-center text-muted-foreground text-xs font-mono">{fmtDate(tok.expires_at)}</td>
                        <td className="px-4 py-3 text-center">
                          {isRevoked ? (
                            <span className="inline-flex items-center px-2 py-0.5 text-xs font-medium rounded bg-red-500/10 text-red-400">{t("profile.statusRevoked")}</span>
                          ) : isExpired ? (
                            <span className="inline-flex items-center px-2 py-0.5 text-xs font-medium rounded bg-muted text-muted-foreground">{t("profile.statusExpired")}</span>
                          ) : (
                            <span className="inline-flex items-center px-2 py-0.5 text-xs font-medium rounded bg-emerald-500/10 text-emerald-400">{t("profile.statusActive")}</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-center text-muted-foreground text-xs">
                          {tok.last_used_at ? fmtDateTime(tok.last_used_at) : "—"}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="flex items-center justify-end gap-1">
                            {isActive && (
                              <button
                                onClick={() => handleSetRevoked(tok, true)}
                                className="p-1.5 rounded hover:bg-muted transition-colors text-muted-foreground hover:text-amber-500"
                                title={t("profile.revoke")}
                              >
                                <Ban className="h-4 w-4" />
                              </button>
                            )}
                            {isRevoked && (
                              <button
                                onClick={() => handleSetRevoked(tok, false)}
                                className="p-1.5 rounded hover:bg-muted transition-colors text-muted-foreground hover:text-emerald-500"
                                title={t("users.tokenReactivate")}
                              >
                                <RotateCcw className="h-4 w-4" />
                              </button>
                            )}
                            <button
                              onClick={() => setDeletingToken(tok)}
                              className="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors text-muted-foreground hover:text-red-500"
                              title={t("common.delete")}
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {deletingToken && (
        <ConfirmModal
          icon={Trash2}
          iconBg="bg-red-100 dark:bg-red-900/30"
          iconColor="text-red-600 dark:text-red-400"
          title={t("users.tokenDeleteTitle")}
          message={<>{t("users.tokenDeleteConfirmPrefix")}<strong>{deletingToken.name}</strong>{t("users.tokenDeleteConfirmSuffix")}</>}
          confirmLabel={t("common.delete")}
          confirmVariant="destructive"
          onClose={() => setDeletingToken(null)}
          onConfirm={() => handleDeleteToken(deletingToken.id)}
        />
      )}
    </div>
  );
}
