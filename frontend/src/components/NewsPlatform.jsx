import { useState, useEffect, useCallback } from 'react';
import {
  Menu, X, Search, Bell, User, Bookmark, Heart, Share2,
  MessageCircle, TrendingUp, ChevronRight, Send, LogOut, Play, Square
} from 'lucide-react';

const API_BASE = "http://localhost:8000";

const TRACKERS = /(utm_[^=&]+|fbclid|gclid|mc_cid|mc_eid)=[^&]*/gi;
function canonUrl(u) {
  if (!u) return "";
  let s = (u || "").trim();
  s = s.replace(TRACKERS, "");
  if (s.endsWith("?") || s.endsWith("&")) s = s.slice(0, -1);
  return s;
}

async function postJSON(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`${url} ${res.status}`);
  return res.json();
}

async function askRAG(question) {
  const res = await fetch(`${API_BASE}/rag/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, top_k: 3 })
  });
  if (!res.ok) throw new Error(`RAG ${res.status}`);
  return res.json();
}

function stop(e) {
  if (!e) return;
  e.preventDefault();
  e.stopPropagation();
}

async function onLikeClick(e, user, article, saveInteraction) {
  stop(e);
  if (!user) return;
  await saveInteraction(article, 'like');
}

async function onSaveClick(e, user, article, saveInteraction) {
  stop(e);
  if (!user) return;
  await saveInteraction(article, 'bookmark');
}

function onCommentClick(e, article, openComment) {
  stop(e);
  openComment(article);
}

async function onShareClick(e, article) {
  stop(e);
  const url = article?.link;
  const title = article?.title || 'PressBot';
  try {
    if (navigator.share) {
      await navigator.share({ title, url });
    } else if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(url);
      alert('Lien copié dans le presse-papiers ✅');
    } else {
      window.open(url, "_blank", "noopener,noreferrer");
    }
  } catch {}
}

function CommentList({ url, currentUser, onDeleted }) {
  return (
    <div className="mt-8 pt-8 border-t border-slate-800">
      <h3 className="text-lg font-semibold text-white mb-4">Comments</h3>
      <p className="text-gray-400 text-sm">Comments section for {url}</p>
    </div>
  );
}

export default function NewsPlatform({ user, onLogout, onOpenProfile }) {
  const [articles, setArticles] = useState([]);
  const [forYou, setForYou] = useState([]);
  const [recoLoading, setRecoLoading] = useState(false);
  const [lastImpressionKey, setLastImpressionKey] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedArticle, setSelectedArticle] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [chatOpen, setChatOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeFeed, setActiveFeed] = useState('all');
  const [selectedLanguage, setSelectedLanguage] = useState('all');
  const [chatMessages, setChatMessages] = useState([
    { type: 'bot', text: "Hi! Ask me about the news and I'll answer with sources." }
  ]);
  const [chatInput, setChatInput] = useState('');
  const [sending, setSending] = useState(false);
  const [userInteractions, setUserInteractions] = useState({
    likes: new Set(),
    bookmarks: new Set(),
    views: new Set()
  });
  const [commentOpenFor, setCommentOpenFor] = useState(null);
  const [commentText, setCommentText] = useState("");
  const [commentCounts, setCommentCounts] = useState({});
  const [isVideoPlaying, setIsVideoPlaying] = useState(true);
  
  const handleCommentDeleted = (url) => {
    setCommentCounts(prev => ({
      ...prev,
      [url]: Math.max(0, (prev[url] || 1) - 1),
    }));
  };

  const fetchUserInteractions = useCallback(async () => {
    if (!user) return;
    try {
      const response = await fetch(`${API_BASE}/interactions/${user.uid}`);
      if (response.ok) {
        const interactions = await response.json();
        const likes = new Set();
        const bookmarks = new Set();
        const views = new Set();
        interactions.forEach(interaction => {
          const id = canonUrl(interaction.article_id);
          if (interaction.type === 'like') likes.add(id);
          if (interaction.type === 'bookmark') bookmarks.add(id);
          if (interaction.type === 'view') views.add(id);
        });
        setUserInteractions({ likes, bookmarks, views });
      }
    } catch (error) {
      console.error("Error fetching interactions:", error);
    }
  }, [user]);

  const fetchArticles = useCallback(async () => {
    try {
      const rssResponse = await fetch(`${API_BASE}/rss`);
      const rssData = await rssResponse.json();
      const rssArticles = rssData.articles ? rssData.articles.flat() : [];

      const newsApiResponse = await fetch(`${API_BASE}/newsapi?language=ar`);
      const newsApiArticles = await newsApiResponse.json();

      setArticles([...rssArticles, ...newsApiArticles]);
    } catch (error) {
      console.error("Error fetching articles:", error);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadCommentCounts = useCallback(async (items) => {
    try {
      const urls = items.map(it => canonUrl(it.link)).filter(Boolean);
      if (!urls.length) return;
      const data = await postJSON(`${API_BASE}/comments/counts`, urls);
      if (data && data.counts) {
        setCommentCounts(prev => ({ ...prev, ...data.counts }));
      }
    } catch {}
  }, []);

  const fetchForYou = useCallback(async () => {
    if (!user?.uid) {
      setForYou([]);
      return;
    }
    
    try {
      setRecoLoading(true);
      const url = `${API_BASE}/reco/for_you?uid=${encodeURIComponent(user.uid)}&k=12`;
      const res = await fetch(url);
      
      if (!res.ok) {
        throw new Error(`reco failed: ${res.status}`);
      }
      
      const data = await res.json();
      const items = Array.isArray(data.items) ? data.items : [];
      setForYou(items);

      const key = items.map(it => canonUrl(it.link)).join("|");
      if (key && key !== lastImpressionKey && items.length > 0) {
        setLastImpressionKey(key);
        postJSON(`${API_BASE}/metrics/impression`, {
          uid: user.uid,
          surface: "for_you",
          items: items.map(it => canonUrl(it.link))
        }).catch(err => console.error("Impression log failed:", err));
      }

      if (items.length) await loadCommentCounts(items);
      
    } catch (e) {
      console.error("Error in fetchForYou:", e);
      setForYou([]);
    } finally {
      setRecoLoading(false);
    }
  }, [user, lastImpressionKey, loadCommentCounts]);

  useEffect(() => {
    fetchArticles();
    if (user) fetchUserInteractions();
  }, [user, fetchUserInteractions, fetchArticles]);

  useEffect(() => {
    if (activeFeed === 'foryou' && user?.uid) {
      fetchForYou();
    }
  }, [activeFeed, user?.uid, fetchForYou]);

  useEffect(() => {
    const baseList = activeFeed === 'foryou' ? forYou : articles;
    if (baseList.length) loadCommentCounts(baseList);
  }, [activeFeed, forYou, articles, loadCommentCounts]);

  const handleArticleClick = async (article) => {
    setSelectedArticle(article);
    if (user) await saveInteraction(article, 'view');
  };

  const saveInteraction = async (article, type) => {
    if (!user || !article) return;
    const articleLink = canonUrl(article.link);
    const interaction = {
      uid: user.uid,
      article_id: articleLink,
      type,
      timestamp: new Date().toISOString(),
      metadata: {
        source: article.source || '',
        title: article.title || ''
      }
    };
    try {
      const response = await fetch(`${API_BASE}/interactions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(interaction)
      });
      if (response.ok) {
        setUserInteractions(prev => {
          const next = { ...prev };
          const key = type === 'like' ? 'likes' : type === 'bookmark' ? 'bookmarks' : 'views';
          const set = new Set(next[key]);
          if (set.has(articleLink)) set.delete(articleLink);
          else set.add(articleLink);
          next[key] = set;
          return next;
        });
        if (activeFeed === 'foryou') fetchForYou();
      }
    } catch (error) {
      console.error("Error saving interaction:", error);
      alert("Impossible d'enregistrer l'action pour le moment.");
    }
  };

  const onClickReco = (item) => {
    postJSON(`${API_BASE}/metrics/click`, {
      uid: user?.uid || null,
      surface: "for_you",
      url: canonUrl(item.link)
    }).catch(() => {});
    window.open(item.link, "_blank", "noopener,noreferrer");
  };

  const openComment = (article) => {
    setCommentOpenFor(article);
    setCommentText("");
  };
  
  const closeComment = () => {
    setCommentOpenFor(null);
    setCommentText("");
  };
  
  const submitComment = async () => {
    if (!user || !commentOpenFor || !commentText.trim()) return;
    const url = canonUrl(commentOpenFor.link);
    try {
      await postJSON(`${API_BASE}/comments`, {
        uid: user.uid,
        url,
        text: commentText.trim(),
        source: commentOpenFor.source || "web",
        title: commentOpenFor.title || "",
      });
      setCommentCounts(prev => ({ ...prev, [url]: (prev[url] || 0) + 1 }));
      if (activeFeed === 'foryou') fetchForYou();
      closeComment();
    } catch (e) {
      console.error("comment failed", e);
    }
  };

  const sendChatMessage = async () => {
    const text = chatInput.trim();
    if (!text || sending) return;

    setChatMessages(prev => [...prev, { type: 'user', text }]);
    setChatInput('');
    setSending(true);

    const pendingId = Symbol('pending');
    setChatMessages(prev => [...prev, { type: 'bot', text: 'Thinking…', _pending: pendingId }]);

    try {
      const { answer, sources } = await askRAG(text);
      setChatMessages(prev => {
        const next = [...prev];
        const idx = next.findIndex(m => m._pending === pendingId);
        if (idx !== -1) next.splice(idx, 1);
        next.push({ type: 'bot', text: answer, sources: sources || [] });
        return next;
      });
    } catch (e) {
      console.error(e);
      setChatMessages(prev => {
        const next = [...prev];
        const idx = next.findIndex(m => m._pending === pendingId);
        if (idx !== -1) next.splice(idx, 1);
        next.push({ type: 'bot', text: "Sorry, I couldn't answer right now." });
        return next;
      });
    } finally {
      setSending(false);
    }
  };

  const detectLanguage = (article) => {
    if (article.language) {
      return article.language.toLowerCase();
    }
    
    const text = (article.title + ' ' + (article.summary || '')).toLowerCase();
    
    if (/[\u0600-\u06FF]/.test(text)) {
      return 'ar';
    }
    
    if (/\b(le|la|les|un|une|des|et|de|du|à|dans|pour|avec|être|avoir)\b/.test(text) || /[àâäéèêëïîôùûüÿç]/.test(text)) {
      return 'fr';
    }
    
    return 'en';
  };

  const playVideo = () => {
    const video = document.querySelector('#weekly-recap-video');
    if (video) {
      video.play();
      setIsVideoPlaying(true);
    }
  };

  const stopVideo = () => {
    const video = document.querySelector('#weekly-recap-video');
    if (video) {
      video.pause();
      video.currentTime = 0;
      setIsVideoPlaying(false);
    }
  };

  const baseList = activeFeed === 'foryou' ? forYou : articles;
  
  const filteredList = baseList.filter(article => {
    const q = searchQuery.toLowerCase();
    const matchesSearch = (
      !q ||
      article.title?.toLowerCase().includes(q) ||
      article.summary?.toLowerCase().includes(q)
    );
    
    if (selectedLanguage === 'all') {
      return matchesSearch;
    }
    
    const articleLang = detectLanguage(article);
    return matchesSearch && articleLang === selectedLanguage;
  });

  return (
    <div className="min-h-screen bg-gray-900">
      <style>{`
        @keyframes marquee {
          0% { transform: translateX(0%); }
          100% { transform: translateX(-50%); }
        }
        .animate-marquee {
          animation: marquee 30s linear infinite;
        }
      `}</style>
      
      <nav className="bg-slate-900 border-b border-slate-800 sticky top-0 z-40 shadow-xl">
        <div className="max-w-7xl mx-auto px-4">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center space-x-4">
              <button
                type="button"
                onClick={() => setSidebarOpen(!sidebarOpen)}
                className="p-2 hover:bg-slate-800 rounded-lg transition-colors text-gray-400 hover:text-gray-200"
              >
                {sidebarOpen ? <X size={20} /> : <Menu size={20} />}
              </button>
              <h1 className="text-2xl font-bold bg-gradient-to-r from-cyan-400 to-blue-500 bg-clip-text text-transparent">
                PressBot
              </h1>
              <div className="flex items-center gap-2 ml-3 px-3 py-1 bg-red-600 rounded-full">
                <span className="w-2 h-2 bg-white rounded-full animate-pulse"></span>
                <span className="text-xs font-bold text-white uppercase">Live</span>
              </div>
            </div>

            <div className="flex-1 max-w-2xl mx-8">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-500" size={20} />
                <input
                  type="text"
                  placeholder="Search news..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-10 pr-4 py-2 bg-slate-800 border border-slate-700 rounded-full focus:outline-none focus:ring-2 focus:ring-cyan-500 focus:border-transparent transition-all text-gray-200 placeholder-gray-500"
                />
              </div>
            </div>

            <div className="flex items-center space-x-2">
              <button type="button" className="p-2 hover:bg-slate-800 rounded-full relative transition-colors text-gray-400 hover:text-gray-200">
                <Bell size={20} />
                <span className="absolute top-1 right-1 w-2 h-2 bg-cyan-500 rounded-full"></span>
              </button>

              <button
                type="button"
                onClick={onOpenProfile}
                className="flex items-center space-x-2 px-3 py-2 bg-slate-800 rounded-full border border-slate-700 hover:bg-slate-700"
                title="Open profile"
              >
                <User size={16} className="text-gray-400" />
                <span className="text-sm font-medium text-gray-200">{user?.display_name || "Guest"}</span>
              </button>

              <button
                type="button"
                onClick={onLogout}
                className="p-2 hover:bg-red-900 hover:bg-opacity-20 text-red-400 rounded-full transition-colors"
                title="Logout"
              >
                <LogOut size={20} />
              </button>
            </div>
          </div>

          <div className="flex items-center gap-2 pb-3">
            <button
              type="button"
              onClick={() => setActiveFeed('all')}
              className={`px-3 py-1 rounded-full border text-sm ${activeFeed==='all' ? 'border-cyan-500 text-cyan-400' : 'border-slate-700 text-gray-400'}`}
            >
              All
            </button>
            <button
              type="button"
              onClick={() => setActiveFeed('foryou')}
              className={`px-3 py-1 rounded-full border text-sm ${activeFeed==='foryou' ? 'border-cyan-500 text-cyan-400' : 'border-slate-700 text-gray-400'}`}
            >
              For you
            </button>
            {activeFeed==='foryou' && (
              <span className="text-xs text-gray-500 ml-1">
                {recoLoading ? 'Refreshing…' : forYou.length ? `${forYou.length} items` : 'No recommendations yet'}
              </span>
            )}
            
            <div className="ml-auto flex items-center gap-2">
              <span className="text-xs text-gray-500">Language:</span>
              <button
                type="button"
                onClick={() => setSelectedLanguage('all')}
                className={`px-3 py-1 rounded-full border text-sm transition-colors ${selectedLanguage==='all' ? 'border-cyan-500 text-cyan-400 bg-cyan-500 bg-opacity-10' : 'border-slate-700 text-gray-400 hover:border-slate-600'}`}
              >
                All
              </button>
              <button
                type="button"
                onClick={() => setSelectedLanguage('en')}
                className={`px-3 py-1 rounded-full border text-sm transition-colors ${selectedLanguage==='en' ? 'border-cyan-500 text-cyan-400 bg-cyan-500 bg-opacity-10' : 'border-slate-700 text-gray-400 hover:border-slate-600'}`}
              >
                English
              </button>
              <button
                type="button"
                onClick={() => setSelectedLanguage('fr')}
                className={`px-3 py-1 rounded-full border text-sm transition-colors ${selectedLanguage==='fr' ? 'border-cyan-500 text-cyan-400 bg-cyan-500 bg-opacity-10' : 'border-slate-700 text-gray-400 hover:border-slate-600'}`}
              >
                Français
              </button>
              <button
                type="button"
                onClick={() => setSelectedLanguage('ar')}
                className={`px-3 py-1 rounded-full border text-sm transition-colors ${selectedLanguage==='ar' ? 'border-cyan-500 text-cyan-400 bg-cyan-500 bg-opacity-10' : 'border-slate-700 text-gray-400 hover:border-slate-600'}`}
              >
                العربية
              </button>
            </div>
          </div>
        </div>
      </nav>

      {!selectedArticle && (
        <div className="bg-red-600 text-white overflow-hidden">
          <div className="flex items-center h-10">
            <div className="px-4 bg-red-700 h-full flex items-center font-bold text-sm uppercase tracking-wide whitespace-nowrap">
              Breaking News
            </div>
            <div className="flex-1 overflow-hidden relative">
              <div className="animate-marquee whitespace-nowrap py-2 px-4">
                {filteredList.slice(0, 5).map((article, idx) => (
                  <span key={idx} className="inline-block mx-8">
                    <span className="font-semibold">{article.source}</span>: {article.title}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {!selectedArticle && (
        <div className="relative w-full h-[550px] overflow-hidden border-b border-slate-800">
          <img
            src="https://images.unsplash.com/photo-1504711434969-e33886168f5c?w=1200&h=800&fit=crop"
            alt="News Background"
            className="absolute inset-0 w-full h-full object-cover"
            style={{ filter: 'brightness(0.4)' }}
          />
          
          <div className="absolute inset-0 bg-gradient-to-t from-gray-900 via-gray-900/50 to-transparent"></div>
          
          <div className="relative z-10 h-full max-w-7xl mx-auto px-8 flex flex-col justify-end pb-12">
            <div className="max-w-3xl">
            

              <span className="inline-block px-4 py-1.5 bg-red-600 text-white text-xs font-bold uppercase tracking-wider rounded mb-4">
                Weekly Recap
              </span>
              <h2 className="text-5xl font-bold text-white mb-4 leading-tight">
                Your Personalized News Highlights
              </h2>
              <p className="text-xl text-gray-200 mb-6 leading-relaxed">
                Stay informed with the most important stories curated just for you
              </p>
              <div className="flex items-center gap-4">
                <button
                  type="button"
                  onClick={() => setActiveFeed('foryou')}
                  className="px-6 py-3 bg-red-600 hover:bg-red-700 text-white font-semibold rounded transition-colors"
                >
                  Explore Your Feed
                </button>
                <button
                  type="button"
                  onClick={() => setChatOpen(true)}
                  className="px-6 py-3 bg-white/10 hover:bg-white/20 backdrop-blur-sm text-white font-semibold rounded border border-white/20 transition-colors"
                >
                  Ask AI Assistant
                </button>
              </div>
            </div>
          </div>
          
          <div className="absolute bottom-4 left-1/2 transform -translate-x-1/2 z-10 animate-bounce">
            <ChevronRight className="rotate-90 text-white/60" size={24} />
          </div>
        </div>
      )}

      {!selectedArticle && (
        <div className="relative w-full bg-slate-900 border-b border-slate-800">
          <div className="max-w-7xl mx-auto px-8 py-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <span className="inline-block px-3 py-1 bg-red-600 text-white text-xs font-bold uppercase tracking-wider rounded">
                  Weekly Recap
                </span>
                <h2 className="text-2xl font-bold text-white">
                  Top News This Week
                </h2>
              </div>
             
            </div>
            
            <div className="relative w-full h-[400px] rounded-xl overflow-hidden shadow-2xl">
              <video
                id="weekly-recap-video"
                loop
                playsInline
                className="absolute inset-0 w-full h-full object-cover"
              >
                <source src="http://localhost:8000/weekly_recap_2025-10-26.mp4" type="video/mp4" />
              </video>
              
              <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent"></div>
              
              <div className="absolute top-4 right-4 flex gap-2 z-20">
                <button
                  type="button"
                  onClick={playVideo}
                  disabled={isVideoPlaying}
                  className="p-3 bg-black/50 hover:bg-black/70 backdrop-blur-sm text-white rounded-full transition-all hover:scale-110 disabled:opacity-50 disabled:cursor-not-allowed"
                  title="Play"
                >
                  <Play size={24} />
                </button>
                <button
                  type="button"
                  onClick={stopVideo}
                  disabled={!isVideoPlaying}
                  className="p-3 bg-black/50 hover:bg-black/70 backdrop-blur-sm text-white rounded-full transition-all hover:scale-110 disabled:opacity-50 disabled:cursor-not-allowed"
                  title="Stop"
                >
                  <Square size={24} />
                </button>
              </div>
              
              <div className="absolute bottom-0 left-0 right-0 p-6">
                <div className="flex items-center gap-2 mb-2">
                  <span className="px-2 py-1 bg-red-600 text-white text-xs font-bold uppercase rounded">
                    Video
                  </span>
                  <span className="text-sm text-gray-300">Weekly Highlights</span>
                </div>
                <h3 className="text-2xl font-bold text-white mb-2">
                  Your Personalized News Summary
                </h3>
                <p className="text-gray-300 text-sm">
                  Key stories and developments that matter to you this week
                </p>
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="flex max-w-7xl mx-auto">
        <aside className={`${sidebarOpen ? 'w-64' : 'w-0'} transition-all duration-300 overflow-hidden bg-slate-900 border-r border-slate-800 h-[calc(100vh-4rem)] sticky top-16`}>
          <div className="p-4">
            <h2 className="text-xs font-semibold text-gray-500 uppercase mb-4 tracking-wider">Your Interests</h2>
            <div className="space-y-2 mb-6">
              {user?.interests?.map(interest => (
                <div key={interest} className="px-3 py-2 bg-cyan-500 bg-opacity-10 text-cyan-300 rounded-lg text-sm font-medium border border-cyan-500 border-opacity-20">
                  {interest}
                </div>
              ))}
            </div>

            {userInteractions.bookmarks.size > 0 && (
              <div className="mt-8">
                <h2 className="text-xs font-semibold text-gray-500 uppercase mb-4 tracking-wider">
                  Saved Articles
                </h2>
                <div className="text-center py-4 bg-slate-800 bg-opacity-50 rounded-lg border border-slate-700">
                  <p className="text-2xl font-bold text-cyan-400">{userInteractions.bookmarks.size}</p>
                  <p className="text-xs text-gray-500">Articles bookmarked</p>
                </div>
              </div>
            )}
          </div>
        </aside>

        <main className="flex-1 p-6">
          {loading ? (
            <div className="flex flex-col items-center justify-center h-64">
              <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-cyan-500 mb-4"></div>
              <p className="text-gray-400">Loading personalized news...</p>
            </div>
          ) : selectedArticle ? (
            <div className="max-w-4xl mx-auto">
              <button
                type="button"
                onClick={() => setSelectedArticle(null)}
                className="flex items-center text-cyan-400 hover:text-cyan-300 mb-6 transition-colors group"
              >
                <ChevronRight className="rotate-180 group-hover:-translate-x-1 transition-transform" size={20} />
                <span className="ml-2 font-medium">Back to feed</span>
              </button>

              <article className="bg-slate-900 rounded-xl shadow-2xl overflow-hidden border border-slate-800">
                <div className="p-8">
                  <div className="flex items-center justify-between mb-4">
                    <div className="flex items-center space-x-2 text-sm text-gray-500">
                      <span className="font-semibold text-cyan-400 bg-cyan-500 bg-opacity-10 px-3 py-1 rounded-full border border-cyan-500 border-opacity-20">
                        {selectedArticle.source}
                      </span>
                      <span>•</span>
                      <span>{new Date(selectedArticle.published).toLocaleDateString()}</span>
                    </div>
                  </div>

                  <h1 className="text-4xl font-bold text-white mb-6 leading-tight">
                    {selectedArticle.title}
                  </h1>

                  <div className="flex items-center space-x-3 mb-8 pb-8 border-b border-slate-800">
                    <button
                      type="button"
                      onClick={(e) => onLikeClick(e, user, selectedArticle, saveInteraction)}
                      disabled={!user}
                      className={`flex items-center space-x-2 px-4 py-2 rounded-full transition-all border ${
                        userInteractions.likes.has(canonUrl(selectedArticle.link))
                          ? 'bg-red-500 bg-opacity-10 text-red-400 border-red-500 border-opacity-20'
                          : 'bg-slate-800 hover:bg-slate-700 border-slate-700 text-gray-400 hover:text-gray-200'
                      } ${!user ? 'opacity-60 cursor-not-allowed' : ''}`}
                    >
                      <Heart
                        size={18}
                        fill={userInteractions.likes.has(canonUrl(selectedArticle.link)) ? 'currentColor' : 'none'}
                      />
                      <span className="text-sm font-medium">
                        {userInteractions.likes.has(canonUrl(selectedArticle.link)) ? 'Liked' : 'Like'}
                      </span>
                    </button>

                    <button
                      type="button"
                      onClick={(e) => onSaveClick(e, user, selectedArticle, saveInteraction)}
                      disabled={!user}
                      className={`flex items-center space-x-2 px-4 py-2 rounded-full transition-all border ${
                        userInteractions.bookmarks.has(canonUrl(selectedArticle.link))
                          ? 'bg-cyan-500 bg-opacity-10 text-cyan-400 border-cyan-500 border-opacity-20'
                          : 'bg-slate-800 hover:bg-slate-700 border-slate-700 text-gray-400 hover:text-gray-200'
                      } ${!user ? 'opacity-60 cursor-not-allowed' : ''}`}
                    >
                      <Bookmark
                        size={18}
                        fill={userInteractions.bookmarks.has(canonUrl(selectedArticle.link)) ? 'currentColor' : 'none'}
                      />
                      <span className="text-sm font-medium">
                        {userInteractions.bookmarks.has(canonUrl(selectedArticle.link)) ? 'Saved' : 'Save'}
                      </span>
                    </button>

                    <button
                      type="button"
                      onClick={(e) => onCommentClick(e, selectedArticle, openComment)}
                      className="flex items-center space-x-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 rounded-full transition-colors border border-slate-700 text-gray-400 hover:text-gray-200"
                    >
                      <MessageCircle size={18} />
                      <span className="text-sm font-medium">Comment</span>
                    </button>

                    <button
                      type="button"
                      onClick={(e) => onShareClick(e, selectedArticle)}
                      className="flex items-center space-x-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 rounded-full transition-colors border border-slate-700 text-gray-400 hover:text-gray-200"
                    >
                      <Share2 size={18} />
                      <span className="text-sm font-medium">Share</span>
                    </button>
                  </div>

                  <div className="prose max-w-none">
                    <p className="text-lg text-gray-300 leading-relaxed mb-8">
                      {selectedArticle.summary}
                    </p>

                    <a
                      href={selectedArticle.link}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center px-6 py-3 bg-gradient-to-r from-cyan-600 to-blue-600 text-white font-medium rounded-lg hover:shadow-lg hover:shadow-cyan-500/20 transition-all transform hover:scale-105"
                    >
                      Read Full Article
                      <ChevronRight size={18} className="ml-2" />
                    </a>
                  </div>

                  <CommentList
                    url={canonUrl(selectedArticle.link)}
                    currentUser={user}
                    onDeleted={handleCommentDeleted}
                  />
                </div>
              </article>
            </div>
          ) : (
            <>
              {activeFeed==='foryou' && !recoLoading && forYou.length===0 && (
                <div className="mb-4 text-gray-400 text-sm">
                  No recommendations yet. Interact with a few articles to personalize this feed.
                </div>
              )}

              {filteredList.length > 0 && (
                <>
                  <div className="mb-8">
                    {(() => {
                      const featured = filteredList[0];
                      const linkKey = canonUrl(featured.link);
                      const liked = userInteractions.likes.has(linkKey);
                      const saved = userInteractions.bookmarks.has(linkKey);
                      const cCount = commentCounts[linkKey] || 0;

                      return (
                        <article
                          onClick={() => {
                            if (activeFeed === 'foryou') {
                              onClickReco(featured);
                            } else {
                              handleArticleClick(featured);
                            }
                          }}
                          className="bg-slate-900 rounded-xl shadow-2xl overflow-hidden hover:shadow-cyan-500/10 transition-all cursor-pointer group border border-slate-800 hover:border-slate-700"
                        >
                          <div className="p-8">
                            <div className="flex items-center gap-3 mb-4">
                              <span className="text-xs font-bold text-red-500 bg-red-500 bg-opacity-10 px-3 py-1 rounded uppercase border border-red-500 border-opacity-20">
                                Featured
                              </span>
                              <span className="text-xs font-semibold text-cyan-400 bg-cyan-500 bg-opacity-10 px-3 py-1 rounded uppercase border border-cyan-500 border-opacity-20">
                                {featured.source}
                              </span>
                              <span className="text-xs text-gray-500">
                                {new Date(featured.published).toLocaleDateString()}
                              </span>
                            </div>

                            <h2 className="text-3xl font-bold text-white mb-4 leading-tight group-hover:text-cyan-400 transition-colors">
                              {featured.title}
                            </h2>

                            {featured.summary && (
                              <p className="text-base text-gray-400 mb-6 leading-relaxed line-clamp-4">
                                {featured.summary}
                              </p>
                            )}

                            <div className="flex items-center gap-4">
                              <button
                                type="button"
                                onClick={(e) => onLikeClick(e, user, featured, saveInteraction)}
                                disabled={!user}
                                className={`flex items-center gap-2 transition-colors ${liked ? 'text-red-400' : 'text-gray-600 hover:text-red-400'} ${!user ? 'opacity-60 cursor-not-allowed' : ''}`}
                              >
                                <Heart size={20} fill={liked ? 'currentColor' : 'none'} />
                              </button>

                              <button
                                type="button"
                                onClick={(e) => onSaveClick(e, user, featured, saveInteraction)}
                                disabled={!user}
                                className={`flex items-center gap-2 transition-colors ${saved ? 'text-cyan-400' : 'text-gray-600 hover:text-cyan-400'} ${!user ? 'opacity-60 cursor-not-allowed' : ''}`}
                              >
                                <Bookmark size={20} fill={saved ? 'currentColor' : 'none'} />
                              </button>

                              <button
                                type="button"
                                onClick={(e) => onCommentClick(e, featured, openComment)}
                                className="relative text-gray-600 hover:text-amber-400 transition-colors flex items-center gap-1"
                              >
                                <MessageCircle size={20} />
                                {cCount > 0 && <span className="text-sm">{cCount}</span>}
                              </button>

                              <button
                                type="button"
                                onClick={(e) => onShareClick(e, featured)}
                                className="text-gray-600 hover:text-purple-400 transition-colors"
                              >
                                <Share2 size={20} />
                              </button>
                            </div>
                          </div>
                        </article>
                      );
                    })()}
                  </div>

                  <div className="flex items-center justify-between mb-6">
                    <h3 className="text-2xl font-bold text-white">Latest Stories</h3>
                    <div className="h-px flex-1 bg-gradient-to-r from-slate-800 to-transparent ml-6"></div>
                  </div>
                </>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                {filteredList.slice(1).map((article, index) => {
                  const linkKey = canonUrl(article.link);
                  const liked = userInteractions.likes.has(linkKey);
                  const saved = userInteractions.bookmarks.has(linkKey);
                  const cCount = commentCounts[linkKey] || 0;

                  return (
                    <article
                      key={index}
                      onClick={() => {
                        if (activeFeed === 'foryou') {
                          onClickReco(article);
                        } else {
                          handleArticleClick(article);
                        }
                      }}
                      className="bg-slate-900 rounded-xl shadow-xl overflow-hidden hover:shadow-2xl hover:shadow-cyan-500/10 transition-all cursor-pointer group transform hover:-translate-y-1 border border-slate-800 hover:border-slate-700"
                    >
                      <div className="p-6">
                        <div className="flex items-center justify-between mb-3">
                          <span className="text-xs font-semibold text-cyan-400 bg-cyan-500 bg-opacity-10 px-3 py-1 rounded-full uppercase border border-cyan-500 border-opacity-20">
                            {article.source}
                          </span>
                          <span className="text-xs text-gray-500">
                            {new Date(article.published).toLocaleDateString()}
                          </span>
                        </div>

                        <h3 className="text-lg font-bold text-white mb-3 line-clamp-3 group-hover:text-cyan-400 transition-colors leading-snug">
                          {article.title}
                        </h3>

                        {article.summary && (
                          <p className="text-sm text-gray-400 line-clamp-3 mb-4 leading-relaxed">
                            {article.summary}
                          </p>
                        )}

                        <div className="flex items-center justify-between pt-4 border-t border-slate-800">
                          <div className="flex items-center space-x-3">
                            <button
                              type="button"
                              onClick={(e) => onLikeClick(e, user, article, saveInteraction)}
                              disabled={!user}
                              className={`transition-colors ${liked ? 'text-red-400' : 'text-gray-600 hover:text-red-400'} ${!user ? 'opacity-60 cursor-not-allowed' : ''}`}
                            >
                              <Heart size={18} fill={liked ? 'currentColor' : 'none'} />
                            </button>

                            <button
                              type="button"
                              onClick={(e) => onSaveClick(e, user, article, saveInteraction)}
                              disabled={!user}
                              className={`transition-colors ${saved ? 'text-cyan-400' : 'text-gray-600 hover:text-cyan-400'} ${!user ? 'opacity-60 cursor-not-allowed' : ''}`}
                            >
                              <Bookmark size={18} fill={saved ? 'currentColor' : 'none'} />
                            </button>

                            <button
                              type="button"
                              onClick={(e) => onCommentClick(e, article, openComment)}
                              className="relative text-gray-600 hover:text-amber-400 transition-colors"
                            >
                              <MessageCircle size={18} />
                              {cCount > 0 && (
                                <span className="absolute -top-1 -right-2 text-[10px] px-1 rounded bg-amber-500 text-white">
                                  {cCount}
                                </span>
                              )}
                            </button>

                            <button
                              type="button"
                              onClick={(e) => onShareClick(e, article)}
                              className="text-gray-600 hover:text-purple-400 transition-colors"
                            >
                              <Share2 size={18} />
                            </button>
                          </div>
                          <ChevronRight size={18} className="text-gray-600 group-hover:text-cyan-400 group-hover:translate-x-1 transition-all" />
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            </>
          )}
        </main>
      </div>

      <div className="fixed bottom-6 right-6 z-50">
        {chatOpen ? (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl w-96 h-[500px] flex flex-col">
            <div className="bg-gradient-to-r from-cyan-600 to-blue-600 text-white p-4 rounded-t-2xl flex items-center justify-between">
              <div className="flex items-center space-x-3">
                <MessageCircle size={24} />
                <div>
                  <h3 className="font-semibold">News Assistant</h3>
                  <p className="text-xs text-cyan-100">Always here to help</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setChatOpen(false)}
                className="hover:bg-white hover:bg-opacity-20 p-1 rounded transition-colors"
              >
                <X size={20} />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-slate-950">
              {chatMessages.map((msg, idx) => (
                <div
                  key={idx}
                  className={`flex ${msg.type === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[80%] rounded-2xl px-4 py-2 shadow-sm ${
                      msg.type === 'user'
                        ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-white'
                        : 'bg-slate-800 text-gray-200 border border-slate-700'
                    }`}
                  >
                    <p className="text-sm whitespace-pre-wrap">{msg.text}</p>

                    {msg.type === 'bot' && Array.isArray(msg.sources) && msg.sources.length > 0 && (
                      <div className="mt-2 text-xs text-cyan-300">
                        <div className="font-semibold mb-1">Sources:</div>
                        <ul className="list-disc list-inside space-y-1">
                          {msg.sources.map((s, j) => (
                            <li key={j}>
                              <a
                                className="underline hover:text-cyan-200"
                                href={s.url}
                                target="_blank"
                                rel="noreferrer"
                              >
                                [{j + 1}] {s.title || s.url}
                              </a>
                              {s.source ? <span className="text-cyan-400"> — {s.source}</span> : null}
                              {s.date ? <span className="text-cyan-400"> · {s.date}</span> : null}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>

            <div className="p-4 border-t border-slate-800 bg-slate-900 rounded-b-2xl">
              <div className="flex items-center space-x-2">
                <input
                  type="text"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && !sending && sendChatMessage()}
                  placeholder="Ask about the news…"
                  className="flex-1 px-4 py-2 bg-slate-800 border border-slate-700 rounded-full focus:outline-none focus:ring-2 focus:ring-cyan-500 text-gray-200 placeholder-gray-500"
                />
                <button
                  type="button"
                  onClick={sendChatMessage}
                  disabled={sending}
                  className="p-2 bg-gradient-to-r from-cyan-600 to-blue-600 text-white rounded-full hover:shadow-lg hover:shadow-cyan-500/30 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <Send size={20} />
                </button>
              </div>
            </div>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setChatOpen(true)}
            className="bg-gradient-to-r from-cyan-600 to-blue-600 text-white p-4 rounded-full shadow-2xl hover:shadow-cyan-500/50 transition-all hover:scale-110 relative"
          >
            <MessageCircle size={28} />
            <span className="absolute -top-1 -right-1 w-3 h-3 bg-green-500 rounded-full border-2 border-slate-900"></span>
          </button>
        )}
      </div>

      {commentOpenFor && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-slate-900 border border-slate-800 rounded-xl w-full max-w-lg p-4">
            <div className="flex items-center justify-between mb-3">
              <h4 className="text-white font-semibold">Add a comment</h4>
              <button type="button" onClick={closeComment} className="text-gray-400 hover:text-gray-200">
                <X size={18} />
              </button>
            </div>
            <p className="text-sm text-gray-400 mb-3 line-clamp-2">{commentOpenFor?.title}</p>
            <textarea
              value={commentText}
              onChange={e => setCommentText(e.target.value)}
              placeholder="Share your thoughts..."
              className="w-full h-28 p-3 bg-slate-800 border border-slate-700 rounded-lg text-gray-200 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-cyan-600"
            />
            <div className="flex justify-end gap-2 mt-3">
              <button type="button" onClick={closeComment} className="px-3 py-2 text-gray-300 hover:text-white">Cancel</button>
              <button
                type="button"
                onClick={submitComment}
                disabled={!commentText.trim() || !user}
                className="px-4 py-2 bg-gradient-to-r from-cyan-600 to-blue-600 text-white rounded-md disabled:opacity-50"
              >
                Post
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}