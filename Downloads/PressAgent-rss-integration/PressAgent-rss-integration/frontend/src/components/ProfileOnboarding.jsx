import { useState } from 'react';

const API_BASE = "http://localhost:8000";

export default function ProfileOnboarding({ user, onComplete }) {
  const [interests, setInterests] = useState([]);

  const availableInterests = [
    'Politics', 'Technology', 'Business', 'Sports', 'Entertainment',
    'Science', 'Health', 'World News', 'Climate', 'Finance'
  ];

  const toggleInterest = (interest) => {
    setInterests(prev =>
      prev.includes(interest)
        ? prev.filter(i => i !== interest)
        : [...prev, interest]
    );
  };

  const handleSubmit = async () => {
    if (interests.length === 0) return;

    const newUser = {
      uid: user?.uid || `user_${Date.now()}`,
      email: user?.email || null,
      display_name: user?.displayName || null,
      photo_url: user?.photoURL || null,
      preferences: { interests },
      created_at: new Date().toISOString(),
      last_active: new Date().toISOString(),
    };

    try {
      const response = await fetch(`${API_BASE}/users/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newUser),
      });

      if (response.ok) {
        onComplete(newUser);
      } else {
        console.error("Failed to register user");
        onComplete(newUser);
      }
    } catch (error) {
      console.error("Error registering user:", error);
      onComplete(newUser);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-gray-900 via-slate-900 to-gray-900 px-4">
      <div className="bg-slate-800 bg-opacity-50 backdrop-blur-xl border border-slate-700 p-8 rounded-2xl shadow-2xl w-full max-w-2xl">
        <div className="text-center mb-8">
          <h2 className="text-3xl font-bold text-white mb-2">Set Up Your Profile</h2>
          <p className="text-gray-400">Select topics you’d like to see in your personalized feed</p>
        </div>

        <div className="space-y-6">
          <div>
            <label className="block text-sm font-semibold text-gray-300 mb-3">
              Choose Your Interests <span className="text-gray-500">(at least one)</span>
            </label>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
              {availableInterests.map((interest) => (
                <button
                  key={interest}
                  onClick={() => toggleInterest(interest)}
                  className={`px-4 py-2 rounded-lg font-medium transition-all border ${
                    interests.includes(interest)
                      ? 'bg-cyan-500 bg-opacity-20 text-cyan-300 border-cyan-500 shadow-lg shadow-cyan-500/20'
                      : 'bg-slate-900 text-gray-400 border-slate-700 hover:border-slate-600 hover:text-gray-300'
                  }`}
                >
                  {interest}
                </button>
              ))}
            </div>
          </div>

          <button
            onClick={handleSubmit}
            disabled={interests.length === 0}
            className="w-full py-3 bg-gradient-to-r from-cyan-600 to-blue-600 text-white rounded-lg font-semibold hover:shadow-lg hover:shadow-cyan-500/20 transition-all disabled:opacity-50 disabled:cursor-not-allowed disabled:shadow-none"
          >
            Continue to News Feed
          </button>

          <p className="text-xs text-gray-500 text-center">
            By continuing, you agree to our Terms of Service and Privacy Policy
          </p>
        </div>
      </div>
    </div>
  );
}
