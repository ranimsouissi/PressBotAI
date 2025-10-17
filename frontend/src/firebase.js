import { initializeApp } from 'firebase/app';
import { 
  getAuth, 
  signInWithEmailAndPassword, 
  createUserWithEmailAndPassword,
  signInWithPopup, 
  signInWithRedirect,
  getRedirectResult,
  GoogleAuthProvider,
  signOut,
  onAuthStateChanged,
  updateProfile
} from 'firebase/auth';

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

// Optional: Configure Google provider settings
provider.setCustomParameters({
  prompt: 'select_account'
});

const logout = () => signOut(auth);

// Export everything needed by LandingPage component
export { 
  auth, 
  provider,
  signInWithEmailAndPassword, 
  createUserWithEmailAndPassword,
  signInWithRedirect,
  getRedirectResult,
  signInWithPopup,
  logout,
  onAuthStateChanged,
  updateProfile
};