import { useEffect, useState } from "react";
import { User, Bookmark, Heart, MessageCircle } from "lucide-react";

const API_BASE = process.env.REACT_APP_API_BASE || "http://localhost:8000";

export default function Profile({ user, onBack }) {
  const uid = user?.uid;
  const [tab, setTab] = useState("overview"); // overview | saved | likes | comments | settings
  const [profile, setProfile] = useState(null);
  const [saved, setSaved] = useState([]);
  const [likes, setLikes] = useState([]);
  const [comments, setComments] = useState([]);

  // form settings
  const [displayName, setDisplayName] = useState("");
  const [bio, setBio] = useState("");
  const [interests, setInterests] = useState("");

  useEffect(() => {
    if (!uid) return;
    (async () => {
      const p = await fetch(`${API_BASE}/profile/${uid}`).then(r=>r.json());
      setProfile(p);
      setDisplayName(p.display_name || "");
      setBio(p.bio || "");
      setInterests((p.interests || []).join(", "));
    })();
  }, [uid]);

  useEffect(() => {
    if (!uid) return;
    if (tab === "saved") {
      fetch(`${API_BASE}/profile/${uid}/saved?limit=50`).then(r=>r.json()).then(d=>setSaved(d.items||[]));
    } else if (tab === "likes") {
      fetch(`${API_BASE}/profile/${uid}/likes?limit=50`).then(r=>r.json()).then(d=>setLikes(d.items||[]));
    } else if (tab === "comments") {
      fetch(`${API_BASE}/profile/${uid}/comments?limit=50`).then(r=>r.json()).then(d=>setComments(d.items||[]));
    }
  }, [uid, tab]);

  const saveSettings = async () => {
    await fetch(`${API_BASE}/profile/${uid}`,{
      method:"PUT",
      headers:{ "Content-Type":"application/json" },
      body: JSON.stringify({
        display_name: displayName,
        bio,
        interests: interests.split(",").map(s=>s.trim()).filter(Boolean)
      })
    });
    alert("Profile updated ✅");
  };

  if (!uid) return <div className="p-6 text-gray-300">Please log in.</div>;

  return (
    <div className="max-w-5xl mx-auto p-6 text-gray-200">
      {onBack && (
        <button
          type="button"
          onClick={onBack}
          className="mb-4 px-3 py-1 rounded-full border border-slate-700 text-gray-300 hover:text-white"
        >
          ← Back
        </button>
      )}

      <div className="flex items-center gap-4 mb-6">
        <div className="w-16 h-16 rounded-full bg-slate-800 flex items-center justify-center border border-slate-700">
          <User />
        </div>
        <div>
          <div className="text-xl font-semibold">{profile?.display_name || "User"}</div>
          <div className="text-sm text-gray-400">{profile?.bio || "No bio yet."}</div>
          <div className="text-xs text-gray-500 mt-1">
            Interests: {(profile?.interests||[]).join(", ") || "—"}
          </div>
        </div>
        <div className="ml-auto flex gap-4 text-sm">
          <span className="px-3 py-1 rounded bg-slate-800 border border-slate-700">
            <Heart className="inline mr-1" size={14}/> {profile?.counters?.likes ?? 0}
          </span>
          <span className="px-3 py-1 rounded bg-slate-800 border border-slate-700">
            <Bookmark className="inline mr-1" size={14}/> {profile?.counters?.bookmarks ?? 0}
          </span>
          <span className="px-3 py-1 rounded bg-slate-800 border border-slate-700">
            <MessageCircle className="inline mr-1" size={14}/> {profile?.counters?.comments ?? 0}
          </span>
        </div>
      </div>

      <div className="flex gap-2 mb-4">
        {["overview","saved","likes","comments","settings"].map(t => (
          <button
            key={t}
            onClick={()=>setTab(t)}
            className={`px-3 py-1 rounded-full border text-sm ${tab===t?'border-cyan-500 text-cyan-400':'border-slate-700 text-gray-400'}`}
          >
            {t[0].toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      {tab==="overview" && (
        <div className="text-gray-400">
          Welcome to your profile. Explore your saved articles, likes, and comments,
          and adjust your preferences in <span className="text-gray-200">Settings</span>.
        </div>
      )}

      {tab==="saved" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {saved.map((a,i)=>(
            <article key={i} className="bg-slate-900 border border-slate-800 rounded-lg p-4">
              <div className="text-xs text-gray-500 mb-1">{a.source} · {a.published ? new Date(a.published).toLocaleDateString() : ""}</div>
              <a href={a.link} target="_blank" rel="noreferrer" className="text-white font-semibold hover:text-cyan-400">{a.title}</a>
              {a.summary && <p className="text-sm text-gray-400 mt-2 line-clamp-3">{a.summary}</p>}
            </article>
          ))}
          {saved.length===0 && <div className="text-gray-500">No saved articles yet.</div>}
        </div>
      )}

      {tab==="likes" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {likes.map((a,i)=>(
            <article key={i} className="bg-slate-900 border border-slate-800 rounded-lg p-4">
              <div className="text-xs text-gray-500 mb-1">{a.source} · {a.published ? new Date(a.published).toLocaleDateString() : ""}</div>
              <a href={a.link} target="_blank" rel="noreferrer" className="text-white font-semibold hover:text-cyan-400">{a.title}</a>
              {a.summary && <p className="text-sm text-gray-400 mt-2 line-clamp-3">{a.summary}</p>}
            </article>
          ))}
          {likes.length===0 && <div className="text-gray-500">No likes yet.</div>}
        </div>
      )}

      {tab==="comments" && (
        <div className="space-y-3">
          {comments.map((c)=>(
            <div key={c.id} className="bg-slate-900 border border-slate-800 rounded-lg p-4">
              <div className="text-xs text-gray-500 mb-1">
                {new Date(c.timestamp).toLocaleString()} · {c.source || ""} · {c.title || ""}
              </div>
              <div className="text-gray-200 text-sm whitespace-pre-wrap mb-2">{c.text}</div>
              <a href={c.url} target="_blank" rel="noreferrer" className="text-cyan-400 text-sm underline">Open article</a>
            </div>
          ))}
          {comments.length===0 && <div className="text-gray-500">No comments yet.</div>}
        </div>
      )}

      {tab==="settings" && (
        <div className="max-w-xl space-y-3">
          <div>
            <label className="block text-sm text-gray-400 mb-1">Display name</label>
            <input value={displayName} onChange={e=>setDisplayName(e.target.value)}
                   className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded text-gray-200"/>
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">Bio</label>
            <textarea value={bio} onChange={e=>setBio(e.target.value)}
                      className="w-full h-24 px-3 py-2 bg-slate-800 border border-slate-700 rounded text-gray-200"/>
          </div>
          <div>
            <label className="block text-sm text-gray-400 mb-1">Interests (comma separated)</label>
            <input value={interests} onChange={e=>setInterests(e.target.value)}
                   className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded text-gray-200"/>
          </div>
          <button onClick={saveSettings}
                  className="px-4 py-2 bg-gradient-to-r from-cyan-600 to-blue-600 text-white rounded">
            Save
          </button>
        </div>
      )}
    </div>
  );
}
