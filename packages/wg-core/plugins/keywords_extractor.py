from core.page import Page
from core.site import Site

from .base_plugin import BasePlugin

try:
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover - fallback when bs4 is absent
    BeautifulSoup = None  # type: ignore[assignment,misc]  # optional dependency

# Emphasis-carrying tags whose text becomes a keyword, in priority order.
KEYWORD_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6", "b", "strong", "i", "em")


def extract_keywords(html: str) -> list[str]:
    """Return the unique texts of heading/emphasis tags, in tag-priority order.

    The order is the weighting: ``h1`` text comes before ``h2`` text and so on
    down to ``em``. Frequency or position weighting is deliberately not done;
    authors who want exact keywords set ``keywords`` in the front matter.
    """
    if BeautifulSoup is None or not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    keywords: list[str] = []
    seen: set[str] = set()
    for tag in KEYWORD_TAGS:
        for element in soup.find_all(tag):
            text = element.get_text().strip()
            if text and text not in seen:
                seen.add(text)
                keywords.append(text)
    return keywords


class PageKeyWordExtractor(BasePlugin):
    """
    Plugin that extracts keywords from each page's content and adds them to the page metadata.

    ``after_page_parsed`` fires once per page. The hook used to re-scan EVERY
    page of the site on each call, which made builds O(n^2) (1000 posts did
    not finish in 3 minutes). It now handles only the page it was called for,
    so each page is parsed exactly once.
    """

    def __init__(self) -> None:
        super().__init__()
        self._warned_missing_bs4 = False

    def after_page_parsed(self, **kwargs):
        if BeautifulSoup is None:
            if not self._warned_missing_bs4:
                self.logger.warning(
                    "BeautifulSoup is not installed; keyword extraction has been skipped."
                )
                self._warned_missing_bs4 = True
            return

        page = kwargs.get("page")
        if page is not None:
            self._apply(page)
            return

        # Backward compatibility: called without a page, process the whole site.
        site: Site | None = kwargs.get("site")
        if site is not None:
            for site_page in site.get_pages():
                self._apply(site_page)

    @staticmethod
    def _apply(page: Page) -> None:
        if page.keywords:
            return  # author-provided keywords win
        page.keywords = extract_keywords(page.processed_content)
