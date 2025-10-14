// frontend/src/components/CommentList.jsx
import { useEffect, useState, useMemo } from "react";

const API_BASE = process.env.REACT_APP_API_BASE || "http://localhost:8000";

export default function CommentList({ url, currentUser, onDeleted }) {
  const uid = currentUser?.uid || null;
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const canWrite = !!uid && !!url;

  const sorted = useMemo(() => {
    // (sécurité) au cas où le backend n'aurait pas déjà trié
    return [...items].sort(
      (a, b) => String(b.timestamp || "").localeCompare(String(a.timestamp || ""))
    );
  }, [items]);

  useEffect(() => {
    let mounted = true;
    async function run() {
      if (!url) return;
      setLoading(true);
      try {
        const res = await fetch(
          `${API_BASE}/comments/by_article?url=${encodeURIComponent(url)}`
        );
        const data = await res.json();
        if (mounted) setItems(Array.isArray(data.items) ? data.items : []);
      } catch {
        if (mounted) setItems([]);
      } finally {
        if (mounted) setLoading(false);
      }
    }
    run();
    return () => {
      mounted = false;
    };
  }, [url]);

  async function onDelete(id) {
    if (!uid || !id) return;
    try {
      await fetch(`${API_BASE}/comments/${id}`, {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ uid }),
      });
      // Optimiste : on retire localement
      setItems((prev) => prev.filter((x) => x.id !== id));
      // Informe le parent pour décrémenter le badge
      if (onDeleted) onDeleted(url);
    } catch (e) {
      console.error("delete failed", e);
      alert("Unable to delete this comment right now.");
    }
  }

  if (!url) return null;

  return (
    <div className="mt-6">
      <h4 className="text-sm font-semibold text-gray-300 mb-3">
        Comments ({items.length})
      </h4>

      {loading ? (
        <div className="text-gray-500 text-sm">Loading…</div>
      ) : items.length === 0 ? (
        <div className="text-gray-500 text-sm">Be the first to comment.</div>
      ) : (
        <ul className="space-y-3">
          {sorted.map((c) => {
            const mine = canWrite && c.uid === uid;
            return (
              <li
                key={c.id}
                className="p-3 rounded-lg bg-slate-800 border border-slate-700"
              >
                <div className="flex items-center justify-between mb-1">
                  <div className="text-xs text-gray-400">
                    {c.uid || "User"} ·{" "}
                    {c.timestamp
                      ? new Date(c.timestamp).toLocaleString()
                      : ""}
                  </div>
                  {mine && (
                    <button
                      type="button"
                      onClick={() => onDelete(c.id)}
                      className="text-xs text-red-400 hover:text-red-300"
                      title="Delete my comment"
                    >
                      Delete
                    </button>
                  )}
                </div>
                <div className="text-gray-200 text-sm whitespace-pre-wrap">
                  {c.text}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
