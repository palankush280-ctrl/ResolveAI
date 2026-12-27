import { useEffect, useState } from "react";
import { api, setUnauthorizedHandler } from "./api";
import Header from "./components/Header";
import { Spinner } from "./components/ui";
import CustomerLogin from "./pages/CustomerLogin";
import CustomerPortal from "./pages/CustomerPortal";
import type { User } from "./types";

export default function CustomerApp() {
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    document.title = "ResolveAI Support";
    api.me().then(setUser).catch(() => setUser(null)).finally(() => setBooting(false));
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
      await api.logout();
    } catch {
      /* the server could not be reached: the local sign-out below still happens */
    }
    setUser(null);
    setNotice(null);
  }

  if (booting) return <div className="splash"><Spinner /></div>;
  if (!user) return <CustomerLogin notice={notice} onSignedIn={(u) => { setNotice(null); setUser(u); }} />;
  return (
    <div className="app">
      <Header user={user} variant="customer" onSignOut={signOut} onChangePassword={api.changePassword} />
      <main><CustomerPortal user={user} /></main>
    </div>
  );
}
