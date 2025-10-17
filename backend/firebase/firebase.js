// frontend/src/firebase.js
import { initializeApp } from "firebase/app";
import {
  getAuth,
  GoogleAuthProvider,
  signInWithRedirect,
  getRedirectResult,
  signInWithPopup, 
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  updateProfile,
  signOut,
  onAuthStateChanged,
  setPersistence,
  browserLocalPersistence
} from "firebase/auth";

const firebaseConfig = {
  apiKey: "AIzaSyBT6RmnzacVIaxXyXrQ5yPJvrPtQ15crlk",
  authDomain: "pressagent-e9ef3.firebaseapp.com",
  projectId: "pressagent-e9ef3",
  storageBucket: "pressagent-e9ef3.firebasestorage.app",
  messagingSenderId: "986636262413",
  appId: "1:986636262413:web:98f9c8f711889183ea4944",
  measurementId: "G-6PQKXM5LNX"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
const auth = getAuth(app);
const provider = new GoogleAuthProvider();

// Show account chooser
provider.setCustomParameters({
  prompt: "select_account"
});

// Persist session
setPersistence(auth, browserLocalPersistence);

export {
  auth,
  provider,
  signInWithRedirect,
  getRedirectResult,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signInWithPopup,
  updateProfile,
  signOut,
  onAuthStateChanged
};
