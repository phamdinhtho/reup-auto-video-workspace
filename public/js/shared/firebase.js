import { initializeApp } from "https://www.gstatic.com/firebasejs/12.14.0/firebase-app.js";
import {
  getDatabase, ref, set, get, update, remove,
  onValue, onChildAdded, push, serverTimestamp, onDisconnect,
  query, limitToLast, orderByKey
} from "https://www.gstatic.com/firebasejs/12.14.0/firebase-database.js";
import {
  getAuth, signInAnonymously, GoogleAuthProvider,
  signInWithPopup, createUserWithEmailAndPassword,
  signInWithEmailAndPassword, onAuthStateChanged,
  updateProfile, signOut, linkWithPopup
} from "https://www.gstatic.com/firebasejs/12.14.0/firebase-auth.js";
import { FIREBASE_CONFIG } from "./config.js";

const app = initializeApp(FIREBASE_CONFIG);

export const db   = getDatabase(app);
export const auth = getAuth(app);

export {
  ref, set, get, update, remove,
  onValue, onChildAdded, push, serverTimestamp, onDisconnect,
  query, limitToLast, orderByKey,
  signInAnonymously, GoogleAuthProvider,
  signInWithPopup, createUserWithEmailAndPassword,
  signInWithEmailAndPassword, onAuthStateChanged,
  updateProfile, signOut, linkWithPopup
};
