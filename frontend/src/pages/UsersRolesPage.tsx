import { useEffect, useState } from "react";
import { Button, Card, Input, PageHeader } from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { api, request } from "../services/api";
import type { OrgUser } from "../types/api";
export function UsersRolesPage() {
  const { user } = useAuth();
  const [members, setMembers] = useState<OrgUser[]>([]),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const roles = [
    "viewer",
    "analyst",
    "cloud_admin",
    ...(user?.role === "owner" ? ["org_admin"] : []),
  ];
  async function run(path?: string, method = "POST", data?: object) {
    setBusy(true);
    setError("");
    try {
      if (path)
        await request("/api/v1/org/users" + path, {
          method,
          body: JSON.stringify(data),
        });
      setMembers(await api.listOrgUsers());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    void run();
  }, []);
  const options = roles.map((r) => <option key={r}>{r}</option>);
  return (
    <>
      <PageHeader
        title="Members"
        subtitle="Invitations are delivered to local mail."
      />
      <Card className="p-5">
        <form
          className="flex flex-wrap gap-4 items-end"
          onSubmit={async (e) => {
            e.preventDefault();
            const f = e.currentTarget;
            setBusy(true);
            setError("");
            try {
              await request("/api/v1/org/users", {
                method: "POST",
                body: JSON.stringify(Object.fromEntries(new FormData(f))),
              });
              f.reset();
              await run();
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          <Input label="Full name" name="full_name" required minLength={2} />
          <Input label="Work email" type="email" name="email" required />
          <select aria-label="Role" name="role">
            {options}
          </select>
          <Button disabled={busy}>Invite member</Button>
        </form>
        {error && <p role="alert">{error}</p>}
        {members.map((m) => (
          <div
            key={m.id}
            className="flex flex-wrap items-center gap-4 py-4 border-b text-sm"
          >
            <div className="mr-auto">
              <strong>{m.full_name}</strong>
              <p>{m.email}</p>
            </div>
            {!m.is_active ? (
              "Disabled"
            ) : m.id === user?.user_id || !roles.includes(m.role) ? (
              m.role
            ) : (
              <>
                <select
                  aria-label={"Role for " + m.full_name}
                  disabled={busy}
                  value={m.role}
                  onChange={(e) => {
                    if (confirm("Change role?"))
                      void run("/" + m.id + "/role", "PATCH", {
                        role: e.target.value,
                      });
                  }}
                >
                  {options}
                </select>
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => {
                    if (confirm("Disable member?"))
                      void run("/" + m.id, "DELETE");
                  }}
                >
                  Disable
                </Button>
              </>
            )}
          </div>
        ))}
      </Card>
    </>
  );
}
