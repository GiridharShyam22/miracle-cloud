import { useState, type FormEvent } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Link, useNavigate } from "react-router-dom";
import { Brand } from "../components/Brand";
import { Card, Button, Input } from "../components/ui/primitives";
import { api, changeSession, request } from "../services/api";
const flows: Record<string, [string, string]> = {
  login: ["Welcome back", "Sign in"],
  register: ["Create your organization", "Create account"],
  "verify-email": ["Verify your email", "Verify email"],
  "accept-invite": ["Join your organization", "Accept invite"],
  "forgot-password": ["Recover your account", "Request reset"],
  "reset-password": ["Choose a password", "Reset password"],
};
export const routes = Object.keys(flows);
export function AuthPage({ mode }: { mode: string }) {
  const navigate = useNavigate();
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [uri, setUri] = useState(""),
    [codes, setCodes] = useState<string[]>([]);
  const signup = mode === "register",
    login = mode === "login",
    forgot = mode === "forgot-password",
    mfa = mode === "mfa";
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const payload = Object.fromEntries(new FormData(e.currentTarget));
    if (!payload.totp_code) delete payload.totp_code;
    void run(async () => {
      if (mfa) {
        setCodes(
          (await api.mfaVerify(String(payload.totp_code))).recovery_codes,
        );
        setUri("");
        return;
      }
      const res = await request<{ is_portal_admin?: boolean } | undefined>(
        "/api/v1/auth/" + mode,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      );
      if (login)
        changeSession(res?.is_portal_admin ? "/admin/users" : "/dashboard");
      else
        navigate(
          signup ? "/verify-email" : forgot ? "/reset-password" : "/login",
          { replace: true },
        );
    });
  }
  return (
    <main className="grid place-content-center min-h-screen bg-[#F6F6F4] px-4 py-10 text-sm text-[#181818]">
      <div className="mb-6 flex justify-center">
        <Brand to="/" size={32} />
      </div>
      <Card className="w-[min(420px,90vw)] p-7 space-y-5">
        <h1 className="font-bold tracking-tight text-2xl">
          {mfa ? "Account security" : flows[mode][0]}
        </h1>
        {error && (
          <p role="alert">
            {error}
          </p>
        )}
        {mfa ? (
          codes.length ? (
            <>
              <p>Save these one-time recovery codes privately.</p>
              {codes.map((c) => (
                <code className="block text-center" key={c}>
                  {c}
                </code>
              ))}
              <Button onClick={() => changeSession("/dashboard")}>
                I saved my codes
              </Button>
            </>
          ) : (
            <>
              {!uri ? (
                <Button
                  disabled={busy}
                  onClick={() =>
                    run(async () =>
                      setUri((await api.mfaSetup()).provisioning_uri),
                    )
                  }
                >
                  Set up authenticator
                </Button>
              ) : (
                <>
                  <QRCodeSVG value={uri} className="mx-auto" size={176} />
                  <details>
                    <summary>Enter setup key manually</summary>
                    <code className="break-all">
                      {new URL(uri).searchParams.get("secret")}
                    </code>
                  </details>
                  <form className="space-y-4" onSubmit={submit}>
                    <Input
                      label="Six-digit code"
                      name="totp_code"
                      pattern="[0-9]{6}"
                      required
                    />
                    <Button disabled={busy}>Verify authenticator</Button>
                  </form>
                </>
              )}
              <Button
                variant="outline"
                onClick={() =>
                  run(async () => {
                    await api.logout();
                    changeSession("/login");
                  })
                }
              >
                Sign out
              </Button>
            </>
          )
        ) : (
          <>
            <form className="space-y-4" onSubmit={submit}>
              {signup && (
                <Input
                  name="organization_name"
                  label="Organization name"
                  minLength={2}
                  required
                />
              )}
              {login || signup || forgot ? (
                <>
                  <Input
                    name="organization_slug"
                    placeholder="acme-cloud"
                    label="Organization slug"
                    required
                    pattern="[a-z0-9][a-z0-9\-]*[a-z0-9]"
                  />
                  {signup && (
                    <Input
                      name="full_name"
                      label="Full name"
                      minLength={2}
                      required
                    />
                  )}
                  <Input
                    name="email"
                    label="Work email"
                    type="email"
                    required
                  />
                </>
              ) : (
                <>
                  <Input
                    name="token"
                    label="One-time token"
                    type="password"
                    required
                  />
                  <p>Use the token from backend/.local/private/mail.</p>
                </>
              )}
              {!forgot && (
                <Input
                  label="Password"
                  name="password"
                  type="password"
                  minLength={login ? 1 : 15}
                  placeholder={login ? "" : "At least 15 characters"}
                  required
                />
              )}
              {login && (
                <Input
                  label="Authenticator or recovery code"
                  name="totp_code"
                  placeholder="If enrolled"
                />
              )}
              <Button className="w-full" disabled={busy}>
                {flows[mode][1]}
              </Button>
            </form>
            <div className="flex gap-4 flex-wrap text-xs text-[#525252]">
              {login ? (
                <>
                  <Link className="hover:text-[#181818] underline-offset-4 hover:underline" to="/forgot-password">Forgot password?</Link>
                  <Link className="hover:text-[#181818] underline-offset-4 hover:underline" to="/accept-invite">Join by invitation</Link>
                  <Link className="hover:text-[#181818] underline-offset-4 hover:underline" to="/register">Create workspace</Link>
                </>
              ) : (
                <Link className="hover:text-[#181818] underline-offset-4 hover:underline" to="/login">Back to sign in</Link>
              )}
            </div>
          </>
        )}
      </Card>
    </main>
  );
}
