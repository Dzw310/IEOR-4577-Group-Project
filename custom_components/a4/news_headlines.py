"""Assignment 4: News Headlines, a second tool. Given complete; read it, don't edit it.

Recent headlines from Google News, as clean records (headline, source, date,
link) the agent can quote. It exists because Langflow's built-in Web Search
returns a table that reaches the agent as truncated text, with the date, source
and link columns cut off. The News Analyst then kept searching for the dates it
had been told to report until it ran out of steps.

Same four rules as price_analytics.py. Note that this file imports nothing
beyond the standard library, so it needs no package installed.
"""

from lfx.custom import Component
from lfx.io import MessageTextInput, Output
from lfx.schema import Data

FEED = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"
MAX_RESULTS = 8

_DESC_NEWS = (
    "Recent news headlines from Google News for a search query, newest first. Returns "
    "up to 8 records, each with headline, source, published date and link. Use a short "
    "query naming the company or topic, e.g. 'NVIDIA' or 'chip export rules'. Headlines "
    "only: no article text and no market data. Reads query."
)


class NewsHeadlines(Component):
    display_name = "News Headlines"
    description = "Recent headlines from Google News, with source, date and link."
    icon = "newspaper"
    name = "NewsHeadlines"

    inputs = [
        MessageTextInput(
            name="query",
            display_name="Query",
            info="What to search for, e.g. 'NVIDIA' or 'Microsoft earnings'.",
            tool_mode=True,
            required=True,
        ),
    ]

    outputs = [
        Output(display_name="Headlines", name="news_headlines",
               method="news_headlines", info=_DESC_NEWS),
    ]

    def news_headlines(self) -> Data:
        import email.utils
        import urllib.parse
        import urllib.request
        import xml.etree.ElementTree as ET

        query = str(self.query or "").strip()
        if not query:
            msg = "news_headlines needs `query`, e.g. 'NVIDIA'."
            raise ValueError(msg)
        url = FEED.format(query=urllib.parse.quote(query))
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            root = ET.fromstring(response.read())

        items = []
        for item in root.iter("item"):
            title = item.findtext("title") or ""
            source = item.findtext("source") or ""
            # Google appends " - Source" to every title; keep the headline clean.
            if source and title.endswith(f" - {source}"):
                title = title[: -len(source) - 3]
            published = item.findtext("pubDate") or ""
            try:
                when = email.utils.parsedate_to_datetime(published)
            except (TypeError, ValueError):
                when = None
            items.append({"headline": title, "source": source,
                          "published": when.strftime("%Y-%m-%d") if when else published,
                          "link": item.findtext("link") or "", "_sort": when})
        items.sort(key=lambda x: x["_sort"].timestamp() if x["_sort"] else 0, reverse=True)
        for item in items:
            item.pop("_sort")

        result = {"query": query, "count": min(len(items), MAX_RESULTS),
                  "headlines": items[:MAX_RESULTS]}
        if not items:
            result["note"] = "Google News returned no headlines for this query."
        self.status = result
        return Data(data=result)
