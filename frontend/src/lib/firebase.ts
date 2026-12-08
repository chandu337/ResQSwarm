/** Firebase Web SDK initialization using Vite public environment variables. */

import { getApp, getApps, initializeApp, type FirebaseApp } from "firebase/app";
import {
  browserLocalPersistence,
  getAuth,
  setPersistence,
  type Auth,
} from "firebase/auth";

export interface FirebaseClientConfig {
  apiKey: string;
  authDomain: string;
  projectId: string;
  storageBucket: string;
  messagingSenderId: string;
  appId: string;
  measurementId?: string;
}

const REQUIRED_PUBLIC_KEYS: Array<keyof FirebaseClientConfig> = [
  "apiKey",
  "authDomain",
  "projectId",
  "appId",
];

export function readFirebaseConfig(): FirebaseClientConfig {
  const measurementId = (import.meta.env.VITE_FIREBASE_MEASUREMENT_ID ?? "").trim();
  return {
    apiKey: (import.meta.env.VITE_FIREBASE_API_KEY ?? "").trim(),
    authDomain: (import.meta.env.VITE_FIREBASE_AUTH_DOMAIN ?? "").trim(),
    projectId: (import.meta.env.VITE_FIREBASE_PROJECT_ID ?? "").trim(),
    storageBucket: (import.meta.env.VITE_FIREBASE_STORAGE_BUCKET ?? "").trim(),
    messagingSenderId: (import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID ?? "").trim(),
    appId: (import.meta.env.VITE_FIREBASE_APP_ID ?? "").trim(),
    ...(measurementId ? { measurementId } : {}),
  };
}

export function isFirebaseConfigured(config: FirebaseClientConfig = readFirebaseConfig()): boolean {
  return REQUIRED_PUBLIC_KEYS.every((key) => (config[key] ?? "").length > 0);
}

let cachedApp: FirebaseApp | null = null;
let cachedAuth: Auth | null = null;
let persistenceConfigured = false;

export function getFirebaseAuthInstance(): Auth | null {
  if (cachedAuth) {
    return cachedAuth;
  }
  const config = readFirebaseConfig();
  if (!isFirebaseConfigured(config)) {
    return null;
  }

  if (!cachedApp) {
    cachedApp = getApps().length > 0 ? getApp() : initializeApp(config);
  }
  cachedAuth = getAuth(cachedApp);

  if (!persistenceConfigured) {
    persistenceConfigured = true;
    void setPersistence(cachedAuth, browserLocalPersistence).catch(() => {
      // Browser storage may be restricted in non-standard environments; Auth still functions in memory.
    });
  }

  return cachedAuth;
}
