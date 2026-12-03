"""Self-hosted web fonts.

wg ships Vazirmatn (SIL OFL 1.1) so Persian sites render well without any
request to Google Fonts or another CDN. ``site.font`` selects the font:
``auto`` (default) uses Vazirmatn for Persian/Arabic-script languages and no
bundled font otherwise; ``vazirmatn`` forces it; ``none`` turns it off.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from utils.fs_manager import FileSystemManager

from .l10n import primary_language

FONTS_SOURCE_DIR = Path(__file__).resolve().parent / "static" / "fonts"
FONTS_OUTPUT_DIR = Path("assets") / "wg" / "fonts"
BUNDLED_FONTS = ("vazirmatn",)
ARABIC_SCRIPT_LANGUAGES = {"fa", "ar", "ur", "ps", "ckb"}


def site_font(config: Any) -> str | None:
    value = str(config.get("site.font", "auto") or "auto").strip().lower()
    if value in {"none", "off", "false", "system"}:
        return None
    if value in BUNDLED_FONTS:
        return value
    language = primary_language(str(config.get("site.language", "en") or "en"))
    return "vazirmatn" if language in ARABIC_SCRIPT_LANGUAGES else None


def font_stylesheet(font: str) -> str:
    """Root-relative URL of the font's stylesheet (base_path is added by the renderer)."""
    return f"/{FONTS_OUTPUT_DIR.as_posix()}/{font}/{font}.css"


def copy_font(font: str, output_dir: Path, fs_manager: FileSystemManager) -> None:
    fs_manager.copy_directory(
        FONTS_SOURCE_DIR / font, output_dir / FONTS_OUTPUT_DIR / font, exist_ok=True
    )
