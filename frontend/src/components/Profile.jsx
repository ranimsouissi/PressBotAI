// frontend/src/components/Profile.jsx
import { useEffect, useState } from "react";
import { User, Bookmark, Heart, MessageCircle } from "lucide-react";

const API_BASE = process.env.REACT_APP_API_BASE || "http://localhost:8000";

export default function Profile({ user, onBack }) {
  const uid = user?.uid;
  const [tab, setTab] = useState("overview");
  const [profile, setProfile] = useState(null);
  const [saved, setSaved] = useState([]);
  const [likes, setLikes] = useState([]);
  const [comments, setComments] = useState([]);

  const [displayName, setDisplayName] = useState("");
  const [bio, setBio] = useState("");
  const [interests, setInterests] = useState("");

  useEffect(() => {
    if (!uid) return;
    (async () => {
      const p = await fetch(`${API_BASE}/profile/${uid}`).then(r => r.json());
      setProfile(p);
      setDisplayName(p.display_name || "");
      setBio(p.bio || "");
      setInterests((p.interests || []).join(", "));
    })();
  }, [uid]);

  useEffect(() => {
    if (!uid) return;
    const fetchTabData = async () => {
      if (tab === "saved") {
        const d = await fetch(`${API_BASE}/profile/${uid}/saved?limit=50`).then(r => r.json());
        setSaved(d.items || []);
      } else if (tab === "likes") {
        const d = await fetch(`${API_BASE}/profile/${uid}/likes?limit=50`).then(r => r.json());
        setLikes(d.items || []);
      } else if (tab === "comments") {
        const d = await fetch(`${API_BASE}/profile/${uid}/comments?limit=50`).then(r => r.json());
        setComments(d.items || []);
      }
    };
    fetchTabData();
  }, [uid, tab]);

  const saveSettings = async () => {
    await fetch(`${API_BASE}/profile/${uid}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        display_name: displayName,
        bio,
        interests: interests.split(",").map(s => s.trim()).filter(Boolean)
      })
    });
    alert("Profile updated ✅");
  };

  if (!uid)
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-gray-900 via-slate-900 to-gray-900 text-gray-400">
        Please log in.
      </div>
    );

  return (
    <div className="min-h-screen bg-gradient-to-br from-gray-900 via-slate-900 to-gray-900 flex items-center justify-center px-4 py-10">
      <div className="max-w-4xl w-full bg-slate-800 bg-opacity-60 backdrop-blur-xl border border-slate-700 rounded-2xl p-8 shadow-2xl text-gray-200">
        {onBack && (
          <button
            onClick={onBack}
            className="mb-6 px-4 py-2 rounded-full border border-slate-700 text-gray-300 hover:text-white hover:border-cyan-500 transition-all"
          >
            ← Back
          </button>
        )}

        {/* Header */}
        <div className="flex items-center gap-4 mb-8">
          <div className="w-20 h-20 rounded-full bg-slate-900 flex items-center justify-center border border-slate-700">
            <User size={32} className="text-cyan-400" />
          </div>
          <div>
            <div className="text-2xl font-semibold text-white">
              {profile?.display_name || "User"}
            </div>
            <div className="text-sm text-gray-400">
              {profile?.bio || "No bio yet."}
            </div>
            <div className="text-xs text-gray-500 mt-1">
              Interests: {(profile?.interests || []).join(", ") || "—"}
            </div>
          </div>

          <div className="ml-auto flex gap-3 text-sm">
            <span className="px-3 py-1 rounded bg-slate-900 border border-slate-700 flex items-center gap-1">
              <Heart size={14} className="text-pink-500" /> {profile?.counters?.likes ?? 0}
            </span>
            <span className="px-3 py-1 rounded bg-slate-900 border border-slate-700 flex items-center gap-1">
              <Bookmark size={14} className="text-cyan-400" /> {profile?.counters?.bookmarks ?? 0}
            </span>
            <span className="px-3 py-1 rounded bg-slate-900 border border-slate-700 flex items-center gap-1">
              <MessageCircle size={14} className="text-blue-400" /> {profile?.counters?.comments ?? 0}
            </span>
          </div>
        </div>

        {/* Tabs */}
        <div className="flex flex-wrap gap-2 mb-6">
          {["overview", "saved", "likes", "comments", "settings"].map(t => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`px-4 py-2 rounded-full border text-sm transition-all ${
                tab === t
                  ? "border-cyan-500 text-cyan-400 bg-slate-900"
                  : "border-slate-700 text-gray-400 hover:text-white hover:border-cyan-400"
              }`}
            >
              {t[0].toUpperCase() + t.slice(1)}
            </button>
          ))}
        </div>

        {/* Content */}
        <div className="min-h-[200px]">
          {tab === "overview" && (
            <p className="text-gray-400">
              Welcome to your profile. Explore your saved articles, likes, and comments,
              and adjust your preferences in <span className="text-cyan-400">Settings</span>.
            </p>
          )}

          {tab === "saved" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {saved.map((a, i) => (
                <article
                  key={i}
                  className="bg-slate-900 border border-slate-800 rounded-xl p-4 hover:border-cyan-500 transition-all"
                >
                  <div className="text-xs text-gray-500 mb-1">
                    {a.source} · {a.published ? new Date(a.published).toLocaleDateString() : ""}
                  </div>
                  <a
                    href={a.link}
                    target="_blank"
                    rel="noreferrer"
                    className="text-white font-semibold hover:text-cyan-400"
                  >
                    {a.title}
                  </a>
                  {a.summary && (
                    <p className="text-sm text-gray-400 mt-2 line-clamp-3">{a.summary}</p>
                  )}
                </article>
              ))}
              {saved.length === 0 && (
                <div className="text-gray-500">No saved articles yet.</div>
              )}
            </div>
          )}

          {tab === "likes" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {likes.map((a, i) => (
                <article
                  key={i}
                  className="bg-slate-900 border border-slate-800 rounded-xl p-4 hover:border-cyan-500 transition-all"
                >
                  <div className="text-xs text-gray-500 mb-1">
                    {a.source} · {a.published ? new Date(a.published).toLocaleDateString() : ""}
                  </div>
                  <a
                    href={a.link}
                    target="_blank"
                    rel="noreferrer"
                    className="text-white font-semibold hover:text-cyan-400"
                  >
                    {a.title}
                  </a>
                  {a.summary && (
                    <p className="text-sm text-gray-400 mt-2 line-clamp-3">{a.summary}</p>
                  )}
                </article>
              ))}
              {likes.length === 0 && <div className="text-gray-500">No likes yet.</div>}
            </div>
          )}

          {tab === "comments" && (
            <div className="space-y-3">
              {comments.map(c => (
                <div
                  key={c.id}
                  className="bg-slate-900 border border-slate-800 rounded-xl p-4 hover:border-cyan-500 transition-all"
                >
                  <div className="text-xs text-gray-500 mb-1">
                    {new Date(c.timestamp).toLocaleString()} · {c.source || ""} · {c.title || ""}
                  </div>
                  <div className="text-gray-200 text-sm whitespace-pre-wrap mb-2">
                    {c.text}
                  </div>
                  <a
                    href={c.url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-cyan-400 text-sm underline"
                  >
                    Open article
                  </a>
                </div>
              ))}
              {comments.length === 0 && (
                <div className="text-gray-500">No comments yet.</div>
              )}
            </div>
          )}

          {tab === "settings" && (
            <div className="max-w-xl space-y-4">
              <div>
                <label className="block text-sm text-gray-400 mb-1">Display name</label>
                <input
                  value={displayName}
                  onChange={e => setDisplayName(e.target.value)}
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-gray-200 focus:ring-2 focus:ring-cyan-500 outline-none"
                />
              </div>
              <div>
                <label className="block text-sm text-gray-400 mb-1">Bio</label>
                <textarea
                  value={bio}
                  onChange={e => setBio(e.target.value)}
                  className="w-full h-24 px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-gray-200 focus:ring-2 focus:ring-cyan-500 outline-none"
                />
              </div>
              <div>
                <label className="block text-sm text-gray-400 mb-1">
                  Interests (comma separated)
                </label>
                <input
                  value={interests}
                  onChange={e => setInterests(e.target.value)}
                  className="w-full px-4 py-2 bg-slate-900 border border-slate-700 rounded-lg text-gray-200 focus:ring-2 focus:ring-cyan-500 outline-none"
                />
              </div>
              <button
                onClick={saveSettings}
                className="px-6 py-2 bg-gradient-to-r from-cyan-600 to-blue-600 text-white rounded-lg font-semibold hover:shadow-lg hover:shadow-cyan-500/20 transition-all"
              >
                Save
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
