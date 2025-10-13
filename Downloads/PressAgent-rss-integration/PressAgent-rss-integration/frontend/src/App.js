import { useState, useEffect } from 'react';
import { auth, onAuthStateChanged } from './firebase';
import LandingPage from './components/LandingPage';
import ProfileOnboarding from './components/ProfileOnboarding';
import NewsPlatform from './components/NewsPlatform';
import Profile from './components/Profile'; // ✅ <-- ici (components, pas pages)
import "./i18n";


const API_BASE = process.env.REACT_APP_API_BASE || "http://localhost:8000";

export default function App() {
  // 'landing' | 'onboarding' | 'platform' | 'profile'
  const [currentView, setCurrentView] = useState('landing');
  const [user, setUser] = useState(null);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);

  useEffect(() => {
    const unsub = onAuthStateChanged(auth, async (firebaseUser) => {
      if (!firebaseUser) {
        setUser(null);
        setCurrentView('landing');
        setIsCheckingAuth(false);
        return;
      }
      const userData = {
        uid: firebaseUser.uid,
        email: firebaseUser.email,
        display_name: firebaseUser.displayName,
        photo_url: firebaseUser.photoURL,
        profileComplete: false,
      };
      try {
        const res = await fetch(`${API_BASE}/users/${userData.uid}`);
        if (res.ok) {
          const existing = await res.json();
          setUser({ ...existing, profileComplete: true });
          setCurrentView('platform');
        } else {
          setUser(userData);
          setCurrentView('onboarding');
        }
      } catch {
        setUser(userData);
        setCurrentView('onboarding');
      } finally {
        setIsCheckingAuth(false);
      }
    });
    return () => unsub();
  }, []);

  const handleAuthSuccess = (userData) => {
    setUser(userData);
    setCurrentView('onboarding');
  };

  const handleOnboardingComplete = (completeUser) => {
    setUser(completeUser);
    setCurrentView('platform');
  };

  const handleLogout = async () => {
    try {
      await auth.signOut();
      setUser(null);
      setCurrentView('landing');
    } catch (e) {
      console.error("Logout error:", e);
    }
  };

  // navigation depuis la plateforme vers le profil
  const goToProfile = () => setCurrentView('profile');
  const backToPlatform = () => setCurrentView('platform');

  if (isCheckingAuth) {
    return (
      <div className="min-h-screen bg-gradient-to-br from-gray-900 via-slate-900 to-gray-900 flex items-center justify-center">
        <div className="text-white text-xl">Loading...</div>
      </div>
    );
    }

  if (currentView === 'landing') {
    return <LandingPage onAuthSuccess={handleAuthSuccess} />;
  }

  if (currentView === 'onboarding') {
    return <ProfileOnboarding user={user} onComplete={handleOnboardingComplete} />;
  }

  if (currentView === 'profile') {
    return <Profile user={user} onBack={backToPlatform} />; // ✅ bouton “Back” du profil
  }

  // platform
  return <NewsPlatform user={user} onLogout={handleLogout} onOpenProfile={goToProfile} />; // ✅ bouton “Profile” dans la navbar si tu l’utilises
}
