/** Firebase Authentication context and API Bearer token wiring. */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  onAuthStateChanged,
  signInWithEmailAndPassword,
  signOut,
  type User,
} from "firebase/auth";
import { configureApiAuth } from "../api/client";
import { getFirebaseAuthInstance } from "../lib/firebase";

export interface AuthenticatedOperatorUser {
  uid: string;
  email: string | null;
  displayName: string | null;
  emailVerified: boolean;
}

export interface AuthContextValue {
  user: AuthenticatedOperatorUser | null;
  isGuestDemo: boolean;
  loading: boolean;
  isConfigured: boolean;
  authError: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  enterGuestDemo: () => void;
  exitGuestDemo: () => void;
  getAccessToken: (forceRefresh?: boolean) => Promise<string | null>;
  clearAuthError: () => void;
}

export const AuthContext = createContext<AuthContextValue | null>(null);

function mapFirebaseAuthError(error: unknown): string {
  const code =
    error && typeof error === "object" && "code" in error
      ? String((error as { code: unknown }).code)
      : "";

  switch (code) {
    case "auth/invalid-credential":
    case "auth/wrong-password":
    case "auth/user-not-found":
      return "Invalid email or password. Verify your operator credentials and try again.";
    case "auth/invalid-email":
      return "Please enter a valid operator email address.";
    case "auth/user-disabled":
      return "This operator account has been disabled. Contact an administrator.";
    case "auth/too-many-requests":
      return "Too many failed sign-in attempts. Please wait briefly before retrying.";
    case "auth/network-request-failed":
      return "Network error communicating with Firebase Authentication.";
    default:
      if (error instanceof Error && error.message) {
        return error.message;
      }
      return "Authentication failed. Please try again.";
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const auth = useMemo(() => getFirebaseAuthInstance(), []);
  const isConfigured = auth !== null;

  const [user, setUser] = useState<AuthenticatedOperatorUser | null>(null);
  const [isGuestDemo, setIsGuestDemo] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(isConfigured);
  const [authError, setAuthError] = useState<string | null>(null);
  const firebaseUserRef = useRef<User | null>(null);

  useEffect(() => {
    if (!auth) {
      setLoading(false);
      return;
    }

    const unsubscribe = onAuthStateChanged(
      auth,
      (fbUser) => {
        firebaseUserRef.current = fbUser;
        if (fbUser) {
          setUser({
            uid: fbUser.uid,
            email: fbUser.email,
            displayName: fbUser.displayName,
            emailVerified: fbUser.emailVerified,
          });
        } else {
          setUser(null);
        }
        setLoading(false);
      },
      (err) => {
        firebaseUserRef.current = null;
        setUser(null);
        setAuthError(mapFirebaseAuthError(err));
        setLoading(false);
      }
    );

    return () => {
      unsubscribe();
    };
  }, [auth]);

  const login = useCallback(
    async (email: string, password: string) => {
      if (!auth) {
        const msg =
          "Firebase Web configuration is missing. Set VITE_FIREBASE_* variables to enable sign-in.";
        setAuthError(msg);
        throw new Error(msg);
      }

      const trimmedEmail = email.trim();
      if (!trimmedEmail || !password) {
        const msg = "Operator email and password are required.";
        setAuthError(msg);
        throw new Error(msg);
      }

      setAuthError(null);
      try {
        const cred = await signInWithEmailAndPassword(auth, trimmedEmail, password);
        firebaseUserRef.current = cred.user;
        setIsGuestDemo(false);
        setUser({
          uid: cred.user.uid,
          email: cred.user.email,
          displayName: cred.user.displayName,
          emailVerified: cred.user.emailVerified,
        });
      } catch (err) {
        const friendly = mapFirebaseAuthError(err);
        setAuthError(friendly);
        throw new Error(friendly);
      }
    },
    [auth]
  );

  const logout = useCallback(async () => {
    firebaseUserRef.current = null;
    setUser(null);
    setIsGuestDemo(false);
    if (auth) {
      await signOut(auth);
    }
  }, [auth]);

  const enterGuestDemo = useCallback(() => {
    setAuthError(null);
    firebaseUserRef.current = null;
    setUser(null);
    setIsGuestDemo(true);
  }, []);

  const exitGuestDemo = useCallback(() => {
    setAuthError(null);
    setIsGuestDemo(false);
  }, []);

  const getAccessToken = useCallback(
    async (forceRefresh = false): Promise<string | null> => {
      const current = firebaseUserRef.current ?? auth?.currentUser ?? null;
      if (!current) {
        return null;
      }
      try {
        return await current.getIdToken(forceRefresh);
      } catch {
        return null;
      }
    },
    [auth]
  );

  const handleUnauthorized = useCallback(
    async (status: number, detail: string) => {
      firebaseUserRef.current = null;
      setUser(null);
      setAuthError(
        status === 403
          ? `Access denied (${detail}). Signed out to operator login.`
          : "Your operator session expired or was rejected. Please sign in again."
      );
      if (auth) {
        try {
          await signOut(auth);
        } catch {
          // Session already cleared locally
        }
      }
    },
    [auth]
  );

  useEffect(() => {
    configureApiAuth({
      getAccessToken,
      onUnauthorized: handleUnauthorized,
    });
    return () => {
      configureApiAuth({
        getAccessToken: null,
        onUnauthorized: null,
      });
    };
  }, [getAccessToken, handleUnauthorized]);

  const clearAuthError = useCallback(() => {
    setAuthError(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isGuestDemo,
      loading,
      isConfigured,
      authError,
      login,
      logout,
      enterGuestDemo,
      exitGuestDemo,
      getAccessToken,
      clearAuthError,
    }),
    [
      user,
      isGuestDemo,
      loading,
      isConfigured,
      authError,
      login,
      logout,
      enterGuestDemo,
      exitGuestDemo,
      getAccessToken,
      clearAuthError,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return ctx;
}
