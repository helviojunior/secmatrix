import React, { useState, useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, KeyRound } from "lucide-react";
import { Card, CardContent } from "components/ui/card";
import { Button } from "components/ui/button";
import { Input } from "components/ui/input";
import { Label } from "components/ui/label";
import { useAuth } from "contexts/AuthContext";
import { useI18n } from "i18n";
import api from "lib/api";
import UserTokens from "pages/users/UserTokens";
import UserSecurity from "pages/users/UserSecurity";

function Toggle({ checked, onChange, label, description }) {
  return (
    <div className="flex items-center justify-between rounded-lg border border-border p-4">
      <div className="space-y-0.5">
        <Label>{label}</Label>
        {description && (
          <p className="text-xs text-muted-foreground">{description}</p>
        )}
      </div>
      <button
        type="button"
        onClick={() => onChange(!checked)}
        className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors ${
          checked ? "bg-emerald-500" : "bg-muted"
        }`}
      >
        <span
          className={`inline-block h-4 w-4 transform rounded-full bg-white transition-transform ${
            checked ? "translate-x-6" : "translate-x-1"
          }`}
        />
      </button>
    </div>
  );
}

function ConfirmModal({ icon: Icon, iconBg, iconColor, title, message, confirmLabel, confirmVariant, onClose, onConfirm }) {
  const { t } = useI18n();
  const [loading, setLoading] = useState(false);

  const handleConfirm = async () => {
    setLoading(true);
    try {
      await onConfirm();
    } finally {
      setLoading(false);
    }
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
            <Button variant="outline" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button
              variant={confirmVariant || "default"}
              onClick={handleConfirm}
              loading={loading}
            >
              {confirmLabel}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function UserForm() {
  const { t } = useI18n();
  const { id } = useParams();
  const navigate = useNavigate();
  const { user: currentUser } = useAuth();
  const isEditing = !!id;

  const [email, setEmail] = useState("");
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [isAdmin, setIsAdmin] = useState(false);
  const [companyName, setCompanyName] = useState("");
  const [companyId, setCompanyId] = useState("");
  const [isCompanyAdmin, setIsCompanyAdmin] = useState(false);
  const [companies, setCompanies] = useState([]);
  const [loading, setLoading] = useState(false);
  const [fetching, setFetching] = useState(isEditing);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [showResetConfirm, setShowResetConfirm] = useState(false);
  const [activeTab, setActiveTab] = useState("data");

  // Admin credential-management tabs are system-admin-only and only when editing.
  const showAdminTabs = isEditing && currentUser?.is_admin;

  useEffect(() => {
    const promises = [];

    if (currentUser?.is_admin) {
      promises.push(
        api.get("/api/companies/").then((res) => setCompanies(res.data)).catch(() => {})
      );
    }

    if (isEditing) {
      promises.push(
        api
          .get(`/api/users/${id}/`)
          .then((res) => {
            setEmail(res.data.email);
            setFirstName(res.data.first_name || "");
            setLastName(res.data.last_name || "");
            setIsAdmin(res.data.is_admin);
            setCompanyName(res.data.company_name || "");
          })
          .catch(() => setError(t("users.loadError")))
      );
    }

    Promise.all(promises).finally(() => setFetching(false));
  }, [id, isEditing, currentUser, t]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setSuccessMsg("");
    setLoading(true);

    try {
      if (isEditing) {
        const data = { first_name: firstName, last_name: lastName, company_name: companyName };
        if (currentUser?.is_admin) {
          data.is_admin = isAdmin;
        }
        await api.put(`/api/users/${id}/`, data);
      } else {
        const data = {
          email,
          first_name: firstName,
          last_name: lastName,
          company_name: companyName,
          is_admin: isAdmin,
        };
        if (companyId) {
          data.company_id = companyId;
          data.is_company_admin = isCompanyAdmin;
        }
        await api.post("/api/users/", data);
      }
      navigate("/users");
    } catch (err) {
      const detail = err.response?.data;
      if (typeof detail === "object") {
        const messages = Object.entries(detail)
          .map(([key, val]) => {
            const msgs = Array.isArray(val) ? val.join(", ") : val;
            if (key === "detail" || key === "non_field_errors") return msgs;
            return `${key}: ${msgs}`;
          })
          .join(" | ");
        setError(messages);
      } else {
        setError(t("users.saveError"));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleResetPassword = async () => {
    setError("");
    setSuccessMsg("");
    try {
      const res = await api.post(`/api/users/${id}/reset-password/`);
      setSuccessMsg(res.data.detail || t("users.passwordResetSuccess"));
      setShowResetConfirm(false);
      setTimeout(() => setSuccessMsg(""), 5000);
    } catch (err) {
      setShowResetConfirm(false);
      const detail = err.response?.data?.detail;
      setError(detail || t("users.resetPasswordError"));
    }
  };

  if (fetching) {
    return (
      <div className="flex justify-center py-12">
        <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-primary" />
      </div>
    );
  }

  return (
    <div className="animate-fade-in">
      <button
        onClick={() => navigate(-1)}
        className="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground mb-4 transition-colors"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("common.back")}
      </button>

      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight mb-1">
            {isEditing ? t("users.editTitle") : t("users.new")}
          </h1>
          <p className="text-sm text-muted-foreground">
            {isEditing
              ? t("users.editSubtitle")
              : t("users.newSubtitle")}
          </p>
        </div>
        {isEditing && (
          <Button
            variant="outline"
            onClick={() => setShowResetConfirm(true)}
          >
            <KeyRound className="h-4 w-4 mr-2" />
            {t("users.resetPassword")}
          </Button>
        )}
      </div>

      {showAdminTabs && (
        <div className="flex gap-1 mb-6 border-b border-border">
          {[
            { id: "data", label: t("users.tabData") },
            { id: "security", label: t("users.tabSecurity") },
            { id: "tokens", label: t("users.tabTokens") },
          ].map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`px-4 py-2.5 text-sm font-medium transition-colors border-b-2 -mb-px ${
                activeTab === tab.id
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted-foreground hover:text-foreground"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      )}

      {showAdminTabs && activeTab === "security" && (
        <UserSecurity userId={id} email={email} />
      )}

      {showAdminTabs && activeTab === "tokens" && (
        <UserTokens userId={id} clientId={id} />
      )}

      {(!showAdminTabs || activeTab === "data") && (
      <>
      {successMsg && (
        <div className="rounded-lg p-3 text-sm mb-4 bg-emerald-500/10 border border-emerald-500/30 text-emerald-400">
          {successMsg}
        </div>
      )}

      {error && (
        <div className="rounded-lg p-3 text-sm mb-4 bg-red-500/10 border border-red-500/30 text-red-400">
          {error}
        </div>
      )}

      <Card>
        <CardContent className="pt-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="user-first-name">{t("common.name")}</Label>
                <Input
                  id="user-first-name"
                  value={firstName}
                  onChange={(e) => setFirstName(e.target.value)}
                  placeholder={t("common.name")}
                  autoFocus
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="user-last-name">{t("users.lastName")}</Label>
                <Input
                  id="user-last-name"
                  value={lastName}
                  onChange={(e) => setLastName(e.target.value)}
                  placeholder={t("users.lastName")}
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="user-email">{t("common.email")}</Label>
              <Input
                id="user-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={t("users.emailPlaceholder")}
                required
                disabled={isEditing}
              />
              {!isEditing && (
                <p className="text-xs text-muted-foreground">
                  {t("users.emailHint")}
                </p>
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor="user-company-name">{t("users.company")}</Label>
              <Input
                id="user-company-name"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder={t("users.companyNamePlaceholder")}
              />
              <p className="text-xs text-muted-foreground">
                {t("users.companyNameHint")}
              </p>
            </div>

            {currentUser?.is_admin && (
              <Toggle
                checked={isAdmin}
                onChange={setIsAdmin}
                label={t("users.systemAdmin")}
                description={t("users.systemAdminDesc")}
              />
            )}

            {currentUser?.is_admin && companies.length > 0 && (
              <>
                <div className="space-y-2">
                  <Label htmlFor="user-company">{t("users.company")}</Label>
                  <select
                    id="user-company"
                    value={companyId}
                    onChange={(e) => setCompanyId(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                  >
                    <option value="">{t("users.noCompany")}</option>
                    {companies.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>

                {companyId && (
                  <Toggle
                    checked={isCompanyAdmin}
                    onChange={setIsCompanyAdmin}
                    label={t("users.companyAdmin")}
                    description={t("users.companyAdminDesc")}
                  />
                )}
              </>
            )}

            <div className="flex justify-end gap-3 pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => navigate("/users")}
              >
                {t("common.cancel")}
              </Button>
              <Button type="submit" loading={loading}>
                {isEditing ? t("common.save") : t("common.create")}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
      </>
      )}

      {showResetConfirm && (
        <ConfirmModal
          icon={KeyRound}
          iconBg="bg-amber-100 dark:bg-amber-900/30"
          iconColor="text-amber-600 dark:text-amber-400"
          title={t("users.resetPasswordTitle")}
          message={
            <>
              {t("users.resetConfirmPrefix")}<strong>{email}</strong>{t("users.resetConfirmSuffix")}
            </>
          }
          confirmLabel={t("users.reset")}
          confirmVariant="destructive"
          onClose={() => setShowResetConfirm(false)}
          onConfirm={handleResetPassword}
        />
      )}
    </div>
  );
}
