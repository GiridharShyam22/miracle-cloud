import { Link } from "react-router-dom";
import { Button, Card, PageHeader } from "../components/ui/primitives";
import { useAuth } from "../context/AuthContext";
import { request, changeSession } from "../services/api";
export function OrgSettingsPage() {
  const { user } = useAuth();
  return (
    <>
      <PageHeader title="Account security" subtitle={user?.email || ""} />
      <Card className="p-6 space-y-4">
        <p>
          {user?.mfa_enabled ? (
            "MFA enabled"
          ) : (
            <Link to="/mfa">Set up MFA</Link>
          )}
        </p>
        <Button
          variant="outline"
          onClick={async () => {
            await request("/api/v1/auth/logout-all", { method: "POST" });
            changeSession("/login");
          }}
        >
          Sign out everywhere
        </Button>
      </Card>
    </>
  );
}
