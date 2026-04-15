"""
search_manager.py — Motor de búsqueda multi-proveedor
SearXNG (local, $0) → Tavily (1K/mes gratis) → DuckDuckGo (fallback)
Mismo patrón de failover que platform_manager.py
"""
import os
import json
import time
import logging
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def _load_env():
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())


_load_env()


class SearchResult:
    def __init__(self, title: str, url: str, snippet: str, source: str):
        self.title = title
        self.url = url
        self.snippet = snippet
        self.source = source

    def to_dict(self) -> dict:
        return {"title": self.title, "url": self.url,
                "snippet": self.snippet, "source": self.source}

    def __repr__(self):
        return f"[{self.source}] {self.title}: {self.snippet[:80]}..."


class SearchManager:
    PROVIDERS = ["searxng", "tavily", "duckduckgo"]

    def __init__(self):
        self.searxng_url = os.getenv("SEARXNG_URL", "http://localhost:7777")
        self.tavily_key = os.getenv("TAVILY_API_KEY", "")
        self._cooldowns: dict = {}
        self._cache: dict = {}  # query → (results, timestamp)
        self.CACHE_TTL = 3600  # 1 hour

    def available_providers(self) -> list:
        providers = []
        if self._is_searxng_running():
            providers.append("searxng")
        if self.tavily_key:
            providers.append("tavily")
        providers.append("duckduckgo")  # Always available (best-effort)
        return providers

    def _is_searxng_running(self) -> bool:
        try:
            req = urllib.request.Request(
                f"{self.searxng_url}/search?q=test&format=json",
                headers={"User-Agent": "AgentAutonomo/4.0"}
            )
            with urllib.request.urlopen(req, timeout=3):
                return True
        except Exception:
            return False

    def search(self, query: str, num_results: int = 5,
               category: str = "general") -> list[SearchResult]:
        """
        Search using best available provider.
        Returns list of SearchResult objects.
        """
        # Check cache
        cache_key = f"{query}:{num_results}"
        if cache_key in self._cache:
            results, ts = self._cache[cache_key]
            if time.time() - ts < self.CACHE_TTL:
                logger.debug(f"Cache hit: {query[:50]}")
                return results

        providers = self.available_providers()
        last_error = None

        for provider in providers:
            if provider in self._cooldowns and time.time() < self._cooldowns[provider]:
                continue
            try:
                results = self._search_provider(provider, query, num_results, category)
                if results:
                    self._cache[cache_key] = (results, time.time())
                    logger.info(f"🔍 [{provider}] '{query[:50]}' → {len(results)} results")
                    return results
            except Exception as e:
                last_error = e
                logger.warning(f"[{provider}] search failed: {e}")
                self._cooldowns[provider] = time.time() + 60
                continue

        logger.error(f"All search providers failed for: {query}. Last: {last_error}")
        return []

    def _search_provider(self, provider: str, query: str,
                         num_results: int, category: str) -> list[SearchResult]:
        if provider == "searxng":
            return self._searxng(query, num_results, category)
        elif provider == "tavily":
            return self._tavily(query, num_results)
        elif provider == "duckduckgo":
            return self._duckduckgo(query, num_results)
        return []

    def _searxng(self, query: str, num_results: int,
                 category: str) -> list[SearchResult]:
        params = urllib.parse.urlencode({
            "q": query,
            "format": "json",
            "categories": category,
            "language": "es-MX,en",
        })
        url = f"{self.searxng_url}/search?{params}"
        req = urllib.request.Request(url, headers={"User-Agent": "AgentAutonomo/4.0"})

        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())

        results = []
        for item in data.get("results", [])[:num_results]:
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("content", item.get("snippet", "")),
                source="searxng"
            ))
        return results

    def _tavily(self, query: str, num_results: int) -> list[SearchResult]:
        payload = json.dumps({
            "api_key": self.tavily_key,
            "query": query,
            "max_results": num_results,
            "search_depth": "basic",
            "include_answer": True,
        }).encode()

        req = urllib.request.Request(
            "https://api.tavily.com/search",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())

        results = []
        if data.get("answer"):
            results.append(SearchResult(
                title="Tavily AI Answer",
                url=data.get("results", [{}])[0].get("url", ""),
                snippet=data["answer"],
                source="tavily"
            ))
        for item in data.get("results", [])[:num_results]:
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("content", ""),
                source="tavily"
            ))
        return results[:num_results]

    def _duckduckgo(self, query: str, num_results: int) -> list[SearchResult]:
        """DuckDuckGo Instant Answer API — no key needed."""
        params = urllib.parse.urlencode({
            "q": query,
            "format": "json",
            "no_html": "1",
            "no_redirect": "1",
        })
        url = f"https://api.duckduckgo.com/?{params}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "AgentAutonomo/4.0 (research tool)"
        })

        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())

        results = []
        if data.get("AbstractText"):
            results.append(SearchResult(
                title=data.get("Heading", "DDG Answer"),
                url=data.get("AbstractURL", ""),
                snippet=data["AbstractText"],
                source="duckduckgo"
            ))
        for topic in data.get("RelatedTopics", [])[:num_results]:
            if isinstance(topic, dict) and topic.get("Text"):
                results.append(SearchResult(
                    title=topic.get("Text", "")[:80],
                    url=topic.get("FirstURL", ""),
                    snippet=topic.get("Text", ""),
                    source="duckduckgo"
                ))
        return results[:num_results]

    def fetch_page(self, url: str, max_chars: int = 3000) -> str:
        """Fetch and return text content of a web page."""
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 AgentAutonomo/4.0"
            })
            with urllib.request.urlopen(req, timeout=15) as resp:
                content = resp.read().decode("utf-8", errors="replace")

            # Strip HTML tags (basic)
            import re
            content = re.sub(r'<script[^>]*>.*?</script>', '', content, flags=re.DOTALL)
            content = re.sub(r'<style[^>]*>.*?</style>', '', content, flags=re.DOTALL)
            content = re.sub(r'<[^>]+>', ' ', content)
            content = re.sub(r'\s+', ' ', content).strip()
            return content[:max_chars]
        except Exception as e:
            logger.debug(f"fetch_page failed {url}: {e}")
            return ""

    def status(self) -> dict:
        return {
            "providers": self.available_providers(),
            "searxng_running": self._is_searxng_running(),
            "tavily_configured": bool(self.tavily_key),
            "cache_size": len(self._cache),
            "searxng_url": self.searxng_url,
        }
