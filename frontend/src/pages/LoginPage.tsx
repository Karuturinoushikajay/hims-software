import { useQuery } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, type Me } from "@/lib/api";

type DemoInfo = {
  demo_mode: boolean;
  message: string;
  hint_users?: string[];
  demo_password?: string | null;
};

type Props = {
  onLoggedIn: (me: Me) => void;
};

export function LoginPage({ onLoggedIn }: Props) {
  const { t } = useTranslation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needTotp, setNeedTotp] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const demo = useQuery({
    queryKey: ["demo-info"],
    queryFn: () => api<DemoInfo>("/demo"),
    retry: false,
  });

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const me = await api<Me>("/auth/login", {
        method: "POST",
        json: {
          username,
          password,
          totp_token: totp || undefined,
        },
      });
      onLoggedIn(me);
    } catch (err) {
      const e = err as Error & { code?: string };
      if (e.code === "totp_required") {
        setNeedTotp(true);
        setError("Enter your authenticator code.");
      } else {
        setError(e.message || "Login failed");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>{t("appName")} — {t("login")}</CardTitle>
        </CardHeader>
        <CardContent>
          {demo.data?.demo_mode && (
            <div className="mb-4 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
              <p className="font-medium">Demo only — not for clinical use</p>
              <p className="mt-1 text-amber-900/90">{demo.data.message}</p>
              {demo.data.hint_users && (
                <p className="mt-2 text-xs">
                  Try <code>{demo.data.hint_users[0]}</code>
                  {demo.data.demo_password ? (
                    <>
                      {" "}
                      / <code>{demo.data.demo_password}</code>
                    </>
                  ) : null}
                </p>
              )}
            </div>
          )}
          <form className="space-y-4" onSubmit={(e) => void onSubmit(e)}>
            <div>
              <Label htmlFor="username">{t("username")}</Label>
              <Input
                id="username"
                autoFocus
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            </div>
            <div>
              <Label htmlFor="password">{t("password")}</Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            {(needTotp || totp) && (
              <div>
                <Label htmlFor="totp">{t("totp")}</Label>
                <Input
                  id="totp"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  value={totp}
                  onChange={(e) => setTotp(e.target.value)}
                />
              </div>
            )}
            {error && (
              <p className="text-sm text-red-600" role="alert">
                {error}
              </p>
            )}
            <Button type="submit" className="w-full" disabled={loading}>
              {loading ? "Signing in…" : t("login")}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
