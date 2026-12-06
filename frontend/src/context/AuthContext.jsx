import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const token = localStorage.getItem("healthlens_token");
    if (!token) {
      setReady(true);
      return undefined;
    }
    let ignore = false;
    api
      .get("/api/auth/me")
      .then((response) => {
        if (!ignore) setUser(response.data);
      })
      .catch(() => {
        localStorage.removeItem("healthlens_token");
        if (!ignore) setUser(null);
      })
      .finally(() => {
        if (!ignore) setReady(true);
      });
    return () => {
      ignore = true;
    };
  }, []);

  const value = useMemo(
    () => ({
      user,
      ready,
      async signIn(email, password) {
        const { data } = await api.post("/api/auth/login", { email, password });
        localStorage.setItem("healthlens_token", data.token);
        setUser(data.user);
      },
      async register(name, email, password) {
        const { data } = await api.post("/api/auth/register", { name, email, password });
        localStorage.setItem("healthlens_token", data.token);
        setUser(data.user);
      },
      signOut() {
        localStorage.removeItem("healthlens_token");
        setUser(null);
      },
    }),
    [user, ready],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return value;
}
