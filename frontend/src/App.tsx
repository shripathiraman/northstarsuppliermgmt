import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import {
  fetchMe,
  getAccessToken,
  logout,
  setAccessToken,
  setUnauthorizedHandler,
  type UserSummary,
} from "./api";
import { LoginPage } from "./pages/LoginPage";
import { WorkspacePage } from "./pages/WorkspacePage";

export function App() {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<UserSummary | null>(null);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);
  const [restoringSession, setRestoringSession] = useState<boolean>(
    () => getAccessToken() !== null,
  );

  useEffect(() => {
    setUnauthorizedHandler(() => {
      queryClient.clear();
      setUser(null);
      setSessionNotice("Your session has expired – please sign in again");
    });
    return () => setUnauthorizedHandler(null);
  }, [queryClient]);

  useEffect(() => {
    if (!getAccessToken()) {
      setRestoringSession(false);
      return;
    }

    let cancelled = false;
    fetchMe()
      .then((signedInUser) => {
        if (!cancelled) {
          setUser(signedInUser);
          setSessionNotice(null);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAccessToken(null);
          setUser(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setRestoringSession(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  function handleLoginSuccess(signedInUser: UserSummary) {
    setSessionNotice(null);
    queryClient.clear();
    setUser(signedInUser);
  }

  function handleSignOut() {
    logout();
    queryClient.clear();
    setSessionNotice(null);
    setUser(null);
    if (window.location.pathname !== "/") {
      window.history.replaceState(null, "", "/");
    }
  }

  if (restoringSession) {
    return (
      <main className="grid min-h-screen place-items-center bg-[var(--color-background)] text-sm font-medium text-[var(--color-muted-foreground)]">
        Restoring session...
      </main>
    );
  }

  if (!user) {
    return (
      <LoginPage
        sessionNotice={sessionNotice}
        onLoginSuccess={handleLoginSuccess}
      />
    );
  }

  return <WorkspacePage user={user} onSignOut={handleSignOut} />;
}
