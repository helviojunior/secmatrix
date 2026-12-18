import React from "react";
import { Loader2, ServerCrash } from "lucide-react";
import { Card, CardContent } from "components/ui/card";
import { Button } from "components/ui/button";
import { useI18n } from "i18n";

// Shown before the app can route: while the first /api/auth/config/ call is in
// flight ("loading") and, crucially, when it fails ("error") — e.g. the backend
// is still starting or returning 502. In that case we must NOT fall through to
// the login screen (which looks like a working app on a broken backend); we show
// a clear status box and keep retrying in the background.
//
// It uses the SAME layout as the login screen (light card on #f5f5f7), so the
// pre-auth experience stays visually consistent.
export default function BootStatus({ variant = "loading", onRetry }) {
  const { t } = useI18n();
  const isError = variant === "error";

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#f5f5f7] px-4 py-8 login-page">
      <div className="w-full max-w-[420px]">
        <Card className="shadow-lg border-0 bg-white rounded-2xl">
          <CardContent className="px-8 py-10 text-center animate-fade-in">
            <div className="flex justify-center mb-5">
              {isError ? (
                <div className="flex h-14 w-14 items-center justify-center rounded-full bg-amber-100">
                  <ServerCrash className="h-7 w-7 text-amber-600" />
                </div>
              ) : (
                <Loader2 className="h-10 w-10 text-blue-600 animate-spin" />
              )}
            </div>

            <h1 className="text-2xl font-bold tracking-tight text-gray-900">
              {isError ? t("boot.errorTitle") : t("boot.loadingTitle")}
            </h1>
            <p className="text-sm text-gray-500 mt-2">
              {isError ? t("boot.errorMessage") : t("boot.loadingMessage")}
            </p>

            {isError && (
              <div className="mt-6 flex flex-col items-center gap-3">
                <div className="flex items-center gap-2 text-xs text-gray-400">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  {t("boot.retrying")}
                </div>
                {onRetry && (
                  <Button className="w-full" size="lg" onClick={onRetry}>
                    {t("boot.retryNow")}
                  </Button>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
