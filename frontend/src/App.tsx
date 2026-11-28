import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { logout, setUnauthorizedHandler, type UserSummary } from "./api";
import { LoginPage } from "./pages/LoginPage";
import { WorkspacePage } from "./pages/WorkspacePage";

export function App() {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<UserSummary | null>(null);
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      queryClient.clear();
      setUser(null);
      setSessionNotice("Your session has expired – please sign in again");
    });
    return () => setUnauthorizedHandler(null);
  }, [queryClient]);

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
