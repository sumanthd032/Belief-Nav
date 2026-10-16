import { useEffect, useState } from "react";
import { api, ApiError, setToken } from "../api/client";
import type { Me } from "../api/types";
import { Shell } from "./Shell";
import { ChangePassword, SignIn } from "./SignIn";
import { Workspace } from "./Workspace";

export function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    api
      .me()
      .then(setMe)
      .catch(() => setMe(null))
      .finally(() => setChecked(true));
  }, []);

  if (!checked) return <p className="muted">Loading</p>;
  if (!me)
    return (
      <SignIn
        onSignedIn={async (token) => {
          setToken(token);
          setMe(await api.me());
        }}
      />
    );
  if (me.must_change)
    return <ChangePassword onChanged={async () => setMe(await api.me())} />;
  return (
    <Shell
      me={me}
      workspace={Workspace}
      onSignOut={async () => {
        await api.logout().catch((e: unknown) => {
          if (!(e instanceof ApiError)) throw e;
        });
        setToken(null);
        setMe(null);
      }}
    />
  );
}
