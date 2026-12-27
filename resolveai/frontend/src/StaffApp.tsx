import { useEffect, useState } from "react";
import { api, setUnauthorizedHandler } from "./api";
import Header from "./components/Header";
import { Spinner } from "./components/ui";
import StaffConsole from "./pages/StaffConsole";
import StaffLogin from "./pages/StaffLogin";
import type { User } from "./types";

export default function StaffApp() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    document.title = "ResolveAI Staff Console";
    api.staffMe().then(setUser).catch(() => setUser(null)).finally(() => setBooting(false));
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
      setNotice("Your session has ended. Please sign in again.");
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  async function signOut() {
    try {
      await api.staffLogout();
    } catch {
      /* the server could not be reached: the local sign-out below still happens */
    }
    setUser(null);
    setNotice(null);
  }

  if (booting) return <div className="splash"><Spinner /></div>;
  if (!user) return <StaffLogin notice={notice} onSignedIn={(u) => { setNotice(null); setUser(u); }} />;
  return (
    <div className="app">
      <Header user={user} variant="staff" onSignOut={signOut} onChangePassword={api.staffChangePassword} />
      <main><StaffConsole user={user} /></main>
    </div>
  );
}
