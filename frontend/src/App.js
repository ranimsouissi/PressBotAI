import { useState, useEffect, useCallback } from 'react';
import LandingPage from './components/LandingPage';
import ProfileOnboarding from './components/ProfileOnboarding';
import NewsPlatform from './components/NewsPlatform';
import Profile from './components/Profile';

export default function App() {
  const [authState, setAuthState] = useState('checking'); // 'checking' | 'unauthenticated' | 'onboarding' | 'authenticated'
  const [user, setUser] = useState(null);
  const [currentView, setCurrentView] = useState('news'); // 'news' | 'profile'

  // Check if user is already authenticated on mount
  useEffect(() => {
    const checkAuthState = async () => {
      const storedUser = localStorage.getItem('user');
      
      if (storedUser) {
        const parsedUser = JSON.parse(storedUser);
        if (parsedUser.profileComplete) {
          setUser(parsedUser);
          setAuthState('authenticated');
        } else {
          setUser(parsedUser);
          setAuthState('onboarding');
        }
      } else {
        setAuthState('unauthenticated');
      }
    };

    checkAuthState();
  }, []);

  // Handle successful authentication from landing page
  const handleAuthSuccess = useCallback((userData) => {
    setUser(userData);
    if (userData.profileComplete) {
      setAuthState('authenticated');
    } else {
      setAuthState('onboarding');
    }
  }, []);

  // Handle profile onboarding completion
  const handleOnboardingComplete = useCallback((completeUserData) => {
    const updatedUser = { ...completeUserData, profileComplete: true };
    setUser(updatedUser);
    localStorage.setItem('user', JSON.stringify(updatedUser));
    setAuthState('authenticated');
  }, []);

  // Handle user data updates (from NewsPlatform)
  const handleUpdateUser = useCallback((updatedUserData) => {
    setUser(prevUser => {
      const updatedUser = { ...prevUser, ...updatedUserData };
      localStorage.setItem('user', JSON.stringify(updatedUser));
      return updatedUser;
    });
  }, []);

  // Handle logout
  const handleLogout = useCallback(() => {
    localStorage.removeItem('user');
    setUser(null);
    setAuthState('unauthenticated');
    setCurrentView('news');
  }, []);

  // Handle opening profile page
  const handleOpenProfile = useCallback((uid) => {
    setCurrentView('profile');
  }, []);

  // Handle back to news from profile
  const handleBackToNews = useCallback(() => {
    setCurrentView('news');
  }, []);

  // Show loading state while checking auth
  if (authState === 'checking') {
    return (
      <div className="min-h-screen bg-gradient-to-br from-gray-900 via-slate-900 to-gray-900 flex items-center justify-center">
        <div className="text-white text-xl">Loading...</div>
      </div>
    );
  }

  // Render appropriate component based on auth state
  if (authState === 'unauthenticated') {
    return <LandingPage onAuthSuccess={handleAuthSuccess} />;
  }

  if (authState === 'onboarding') {
    return <ProfileOnboarding user={user} onComplete={handleOnboardingComplete} />;
  }

  // User is fully authenticated and onboarded
  if (currentView === 'profile') {
    return <Profile user={user} onBack={handleBackToNews} />;
  }

  return (
    <NewsPlatform 
      user={user} 
      onLogout={handleLogout}
      onUpdateUser={handleUpdateUser}
      onOpenProfile={handleOpenProfile}
    />
  );
}