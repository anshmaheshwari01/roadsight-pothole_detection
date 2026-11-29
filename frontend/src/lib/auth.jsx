import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken } from "./api.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let alive = true;
    (async () => {
      if (getToken()) {
        try {
          const me = await api("/auth/me");
          if (alive) setUser(me);
        } catch {
          setToken(null);
        }
      }
      if (alive) setReady(true);
    })();
    const out = () => {
      setToken(null);
      setUser(null);
      setNotice("Your session ended. Please sign in again.");
    };
    window.addEventListener("roadsight:signed-out", out);
    return () => {
      alive = false;
      window.removeEventListener("roadsight:signed-out", out);
    };
  }, []);

  const finish = useCallback(async (reply) => {
    setToken(reply.token);
    const me = await api("/auth/me");
    setUser(me);
    setNotice("");
    return me;
  }, []);

  const signIn = useCallback(
    async (email, password, admin = false) =>
      finish(await api(admin ? "/auth/admin/login" : "/auth/login", { method: "POST", json: { email, password } })),
    [finish]
  );
  const register = useCallback(
    async ({ name, email, password, dateOfBirth, parentEmail, parentConsent }) =>
      finish(
        await api("/auth/register", {
          method: "POST",
          json: {
            name: name || null,
            email,
            password,
            date_of_birth: dateOfBirth,
            parent_email: parentEmail || null,
            parent_consent: Boolean(parentConsent),
          },
        })
      ),
    [finish]
  );
  const signOut = useCallback(() => {
    setToken(null);
    setUser(null);
    setNotice("");
  }, []);

  const value = useMemo(
    () => ({ user, ready, notice, signIn, register, signOut, clearNotice: () => setNotice("") }),
    [user, ready, notice, signIn, register, signOut]
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const v = useContext(AuthContext);
  if (!v) throw new Error("useAuth must be used inside AuthProvider");
  return v;
}
