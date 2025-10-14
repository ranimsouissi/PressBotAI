import { useState, useEffect } from "react";
import { Newspaper } from "lucide-react";
import {
  auth,
  provider,
  signInWithRedirect,
  getRedirectResult,
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  updateProfile
} from "../firebase";

export default function LandingPage({ onAuthSuccess }) {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [isCreating, setIsCreating] = useState(false);

  // Handle Firebase Google redirect login
  useEffect(() => {
    const checkRedirect = async () => {
      setIsLoading(true);
      try {
        const result = await getRedirectResult(auth);
        console.log("Redirect result:", result);
        
        if (result?.user) {
          console.log("User from redirect:", result.user);
          
          // Call onAuthSuccess with user data
          onAuthSuccess({
            uid: result.user.uid,
            email: result.user.email,
            display_name: result.user.displayName,
            photo_url: result.user.photoURL,
            profileComplete: false
          });
        } else {
          setIsLoading(false);
        }
      } catch (err) {
        console.error("Redirect error:", err);
        setError(err.message || "Failed to sign in with Google");
        setIsLoading(false);
      }
    };
    
    checkRedirect();
  }, [onAuthSuccess]);

  const handleGoogleSignIn = async () => {
    setIsLoading(true);
    setError("");
    try {
      console.log("Starting Google sign-in redirect...");
      await signInWithRedirect(auth, provider);
    } catch (err) {
      console.error("Google sign-in error:", err);
      setError(err.message);
      setIsLoading(false);
    }
  };

  const handleEmailAuth = async (e) => {
    e.preventDefault();
    
    if (!email || !password || (isCreating && !name)) {
      setError("Please fill in all required fields.");
      return;
    }

    setIsLoading(true);
    setError("");

    try {
      let userCredential;
      if (isCreating) {
        userCredential = await createUserWithEmailAndPassword(auth, email, password);
        await updateProfile(userCredential.user, { displayName: name });
      } else {
        userCredential = await signInWithEmailAndPassword(auth, email, password);
      }

      const user = userCredential.user;
      onAuthSuccess({
        uid: user.uid,
        email: user.email,
        display_name: user.displayName || name,
        photo_url: user.photoURL,
        profileComplete: false
      });
    } catch (err) {
      console.error("Auth error:", err);
      
      // Better error messages
      if (err.code === "auth/too-many-requests") {
        setError("Too many failed attempts. Please try again later or reset your password.");
      } else if (err.code === "auth/wrong-password") {
        setError("Incorrect password. Please try again.");
      } else if (err.code === "auth/user-not-found") {
        setError("No account found with this email.");
      } else if (err.code === "auth/email-already-in-use") {
        setError("An account with this email already exists.");
      } else if (err.code === "auth/weak-password") {
        setError("Password should be at least 6 characters.");
      } else {
        setError(err.message);
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-slate-900 to-gray-900 flex items-center justify-center px-4">
      <div className="max-w-md w-full bg-slate-800 bg-opacity-60 backdrop-blur-xl border border-slate-700 rounded-2xl p-8 shadow-2xl">
        <div className="flex items-center justify-center mb-6">
          <Newspaper className="text-cyan-400 mr-2" size={32} />
          <h1 className="text-3xl font-bold text-white">PressBot</h1>
        </div>

        <h2 className="text-xl text-center font-semibold text-white mb-6">
          {isCreating ? "Create Your Account" : "Welcome Back"}
        </h2>

        {error && (
          <div className="mb-4 p-3 bg-red-500 bg-opacity-10 border border-red-500 rounded text-red-400 text-sm">
            {error}
          </div>
        )}

        <form onSubmit={handleEmailAuth}>
          {isCreating && (
            <input
              type="text"
              placeholder="Full Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full mb-3 px-4 py-3 bg-slate-900 border border-slate-700 rounded-lg text-white placeholder-gray-500 focus:ring-2 focus:ring-cyan-500 outline-none"
            />
          )}

          <input
            type="email"
            placeholder="Email Address"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full mb-3 px-4 py-3 bg-slate-900 border border-slate-700 rounded-lg text-white placeholder-gray-500 focus:ring-2 focus:ring-cyan-500 outline-none"
          />
          <input
            type="password"
            placeholder="Password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full mb-5 px-4 py-3 bg-slate-900 border border-slate-700 rounded-lg text-white placeholder-gray-500 focus:ring-2 focus:ring-cyan-500 outline-none"
          />

          <button
            type="submit"
            disabled={isLoading}
            className="w-full py-3 bg-gradient-to-r from-cyan-600 to-blue-600 text-white rounded-lg font-semibold hover:shadow-lg hover:shadow-cyan-500/20 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isLoading
              ? "Processing..."
              : isCreating
              ? "Create Account"
              : "Sign In"}
          </button>
        </form>

        <div className="text-center my-4 text-gray-400 text-sm">OR</div>

        <button
          onClick={handleGoogleSignIn}
          disabled={isLoading}
          className="w-full py-3 bg-slate-900 text-white rounded-lg font-medium border border-slate-700 hover:bg-slate-800 flex items-center justify-center gap-2 transition-all disabled:opacity-50"
        >
          <img
            src="https://www.svgrepo.com/show/475656/google-color.svg"
            alt="Google"
            className="w-5 h-5"
          />
          Continue with Google
        </button>

        <p className="mt-6 text-center text-gray-400 text-sm">
          {isCreating ? "Already have an account?" : "Don't have an account?"}{" "}
          <button
            type="button"
            onClick={() => {
              setIsCreating(!isCreating);
              setError("");
            }}
            className="text-cyan-400 hover:underline"
          >
            {isCreating ? "Sign In" : "Create one"}
          </button>
        </p>
      </div>
    </div>
  );
}