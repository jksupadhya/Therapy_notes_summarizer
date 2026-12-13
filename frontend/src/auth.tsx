import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "./api";

export type UserRole = "therapist" | "patient";

interface AuthState {
  token: string | null;
  username: string;
  name: string;
  role: UserRole;
  /** The signed-in patient's profile picture (data URL), or "". */
  photo: string;
  setPhoto: (p: string) => void;
  login: (token: string, username: string, name?: string, role?: UserRole) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthState | undefined>(undefined);

const TOKEN_KEY = "tns_token";
const USER_KEY = "tns_user";
const NAME_KEY = "tns_name";
const ROLE_KEY = "tns_role";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [username, setUsername] = useState<string>(() => localStorage.getItem(USER_KEY) || "");
  const [name, setName] = useState<string>(() => localStorage.getItem(NAME_KEY) || "");
  const [role, setRole] = useState<UserRole>(() => (localStorage.getItem(ROLE_KEY) as UserRole) || "therapist");

  const [photo, setPhoto] = useState("");

  useEffect(() => {
    if (!token) {
      setPhoto("");
      return;
    }
    let cancelled = false;
    (role === "patient" ? api.getMyProfile(token) : api.getMyDoctorProfile(token))
      .then((res) => !cancelled && setPhoto(res.photo || ""))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [token, role]);

  const login = (newToken: string, newUser: string, newName?: string, newRole?: UserRole) => {
    const userRole = newRole || "therapist";
    const displayName = newName || newUser;
    localStorage.setItem(TOKEN_KEY, newToken);
    localStorage.setItem(USER_KEY, newUser);
    localStorage.setItem(NAME_KEY, displayName);
    localStorage.setItem(ROLE_KEY, userRole);
    setToken(newToken);
    setUsername(newUser);
    setName(displayName);
    setRole(userRole);
  };

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    localStorage.removeItem(NAME_KEY);
    localStorage.removeItem(ROLE_KEY);
    setToken(null);
    setUsername("");
    setName("");
    setRole("therapist");
  };

  return (
    <AuthContext.Provider value={{ token, username, name, role, photo, setPhoto, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
