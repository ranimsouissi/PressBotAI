# app/services/web_search.py
import requests

def search_latest_news(query: str, max_results: int = 5):
    """
    Perform a live web search for the latest news headlines.
    Uses DuckDuckGo (free & no API key needed).
    """
    try:
        url = f"https://duckduckgo.com/html/?q={query}+site:bbc.com+OR+cnn.com+OR+reuters.com"
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url, headers=headers, timeout=10)
        resp.raise_for_status()
        html = resp.text

        import re
        pattern = re.compile(r'<a rel="nofollow" class="result__a" href="(.*?)">(.*?)</a>')
        matches = pattern.findall(html)

        results = []
        for i, (link, title) in enumerate(matches[:max_results]):
            results.append({
                "title": re.sub(r"<.*?>", "", title),
                "url": link,
                "summary": "",
                "source": "web",
                "date": ""
            })
        return results
    except Exception as e:
        print(f"❌ Web search failed: {e}")
        return []
