"""Where pages come from: live Wikipedia, or fixed test pages."""
import json
import re
import ssl
import urllib.parse
import urllib.request

import certifi

MAX_PAGE_CHARS = 3000
API = "https://en.wikipedia.org/w/api.php"


class Wikipedia:
    """Read-only. Page ids are numbers, so a caller can never supply a URL."""

    def _get(self, **params) -> dict:
        url = f"{API}?{urllib.parse.urlencode({**params, 'format': 'json', 'formatversion': 2})}"
        request = urllib.request.Request(url, headers={"User-Agent": "research-agent-learning-project/0.1"})
        # Some Python installs have no certificate list. Use certifi's; never turn checking off.
        context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(request, timeout=20, context=context) as response:
            return json.load(response)

    def search(self, query: str) -> list[dict]:
        found = self._get(action="query", list="search", srsearch=query, srlimit=3)["query"]["search"]
        return [{"page_id": str(r["pageid"]), "title": r["title"]} for r in found]

    def fetch(self, page_id: str) -> dict:
        if not page_id.isdigit():
            raise ValueError("page_id must be a number returned by search_pages")
        data = self._get(action="query", pageids=page_id, prop="extracts", explaintext=1, exintro=1)
        page = data["query"]["pages"][0]
        if not page.get("extract"):
            raise ValueError("no such page")
        return {"id": page_id, "title": page["title"], "text": page["extract"][:MAX_PAGE_CHARS],
                "url": f"https://en.wikipedia.org/?curid={page_id}"}


STOPWORDS = set("a an the of is in on at to for and or what when who how many does did was were".split())


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - STOPWORDS


class Fixtures:
    def __init__(self, pages: list[dict], fail: str | None = None):
        self.pages, self.fail = {p["id"]: p for p in pages}, fail

    def search(self, query: str) -> list[dict]:
        if self.fail == "search":
            raise ConnectionError("search service unavailable")
        scored = [(len(words(query) & words(p["title"] + " " + p["text"])), p) for p in self.pages.values()]
        ranked = sorted((s for s in scored if s[0]), key=lambda s: -s[0])[:3]
        return [{"page_id": p["id"], "title": p["title"]} for _, p in ranked]

    def fetch(self, page_id: str) -> dict:
        if self.fail == "fetch":
            raise ConnectionError("page service unavailable")
        if page_id not in self.pages:
            raise ValueError("unknown page_id; use an id returned by search_pages")
        p = self.pages[page_id]
        return {"id": page_id, "title": p["title"], "text": p["text"][:MAX_PAGE_CHARS], "url": f"fixture://{page_id}"}


def source_from_env(env: dict):
    """RESEARCH_FIXTURE holds a JSON task; without it, use Wikipedia."""
    if env.get("RESEARCH_FIXTURE"):
        task = json.loads(env["RESEARCH_FIXTURE"])
        return Fixtures(task["pages"], task.get("fail"))
    return Wikipedia()
