import { useState, type FormEvent } from "react";
import { QRCodeSVG } from "qrcode.react";
import { Link, useNavigate } from "react-router-dom";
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
      await request("/api/v1/auth/" + mode, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      if (login) changeSession("/dashboard");
      else
        navigate(
          signup ? "/verify-email" : forgot ? "/reset-password" : "/login",
          { replace: true },
        );
    });
  }
  return (
    <main className="grid place-content-center min-h-screen px-4 py-10 text-sm">
      <Link className="text-center font-bold text-xl mb-5" to="/">
        Nimbus<span className="text-blue-700">IQ</span>
      </Link>
      <Card className="w-[min(410px,90vw)] p-7 space-y-5">
        <h1 className="font-bold tracking-tight text-2xl">
          {mfa ? "Account security" : flows[mode][0]}
        </h1>
        {error && (
          <p className="text-red-700" role="alert">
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
            <div className="flex gap-3 flex-wrap text-xs text-blue-700">
              {login ? (
                <>
                  <Link to="/forgot-password">Forgot password?</Link>
                  <Link to="/accept-invite">Join by invitation</Link>
                  <Link to="/register">Create workspace</Link>
                </>
              ) : (
                <Link to="/login">Back to sign in</Link>
              )}
            </div>
          </>
        )}
      </Card>
    </main>
  );
}
