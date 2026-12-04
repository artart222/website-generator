"""Item 2.7: automated accessibility checks for the themes, shop islands and studio.

``scripts/check_accessibility.py`` checks built HTML (landmarks, skip link,
labels, alt text, names of links and buttons, headings, tabindex, ids,
lang/dir). These tests run it on every bundled theme in English and
Persian with the blog and store starters, on every studio page, and check
the shop islands' keyboard and screen reader behaviour and the studio colours.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest
import yaml
from django.contrib.auth import get_user_model
from django.test import Client

from tests.site_factory import REPO_ROOT, THEMES_ROOT
from tests.test_accessibility import contrast
from tests.test_studio import PASSWORD, _product, manual_order, site_dir  # noqa: F401  (fixtures)

_spec = importlib.util.spec_from_file_location("check_accessibility", REPO_ROOT / "scripts" / "check_accessibility.py")
assert _spec and _spec.loader
a11y = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(a11y)

THEMES = sorted(p.name for p in THEMES_ROOT.iterdir() if (p / "theme.yaml").exists())

GOOD = """<!DOCTYPE html><html lang="fa" dir="rtl"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>
<a class="skip-link" href="#main">رفتن به محتوا</a>
<header><nav aria-label="اصلی"><a href="/">خانه</a></nav></header>
<main id="main"><h1>عنوان</h1><h2>بخش</h2>
<img src="/a.png" alt=""><label for="q">جستجو</label><input id="q" name="q">
<label>ایمیل <input type="email" name="e"></label><button aria-label="بستن">×</button></main>
<footer><p>پاورقی</p></footer></body></html>"""


def test_checker_accepts_a_good_page_and_finds_each_mistake():
    assert a11y.check_html(GOOD) == []
    bad = (
        '<html><body><a href="/x"></a><nav></nav><main><h1>A</h1><h3>B</h3><h1>C</h1>'
        '<img src="/i.png"><input name="q"><select name="s"></select><button></button>'
        '<iframe src="/f"></iframe><span id="d"></span><span id="d"></span>'
        '<div tabindex="2" aria-describedby="nope"></div>'
        '<input type="checkbox" id="t" aria-controls="m"><label for="t"></label><div id="m"></div></main></body></html>'
    )
    text = "\n".join(a11y.check_html(bad, "bad"))
    for expected in (
        "no lang",
        "dir=",
        "skip link",
        "<nav> without aria-label",
        "without alt",
        "<input name='q'> has no label",
        "<select name='s'> has no label",
        "link to '/x' has no text",
        "<button> has no text",
        "<iframe> without title",
        "2 <h1> elements",
        "jumps from h1 to h3",
        'tabindex="2"',
        'duplicate id="d"',
        'aria-describedby="nope"',
        "no <header> landmark outside <main>",
        "no <footer> landmark outside <main>",
        "no viewport meta tag",
        "toggle checkbox (aria-controls=\"m\") has no label with text",
    ):
        assert expected in text, expected


def test_checker_cli_reports_and_fails(tmp_path, capsys):
    (tmp_path / "good.html").write_text(GOOD, encoding="utf-8")
    assert a11y.main([str(tmp_path)]) == 0
    (tmp_path / "bad.html").write_text("<html><body><main></main></body></html>", encoding="utf-8")
    assert a11y.main([str(tmp_path)]) == 1
    assert "bad.html" in capsys.readouterr().out


# -- themes and shop pages ----------------------------------------------------


def _build_starter(root: Path, starter: str, theme: str, language: str) -> Path:
    from core.bootstrap import bootstrap
    from core.project import Project
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager

    scaffold_starter(root, starter, FileSystemManager(), language=language)
    config_path = root / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config.setdefault("theme", {})["name"] = theme
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    Project(bootstrap(str(config_path))).build()
    return root / "output"


@pytest.mark.parametrize("language", ["en", "fa"])
@pytest.mark.parametrize("starter", ["blog", "store"])
@pytest.mark.parametrize("theme", THEMES)
def test_built_pages_pass_the_accessibility_checks(tmp_path, monkeypatch, theme, starter, language):
    root = tmp_path / "site"
    monkeypatch.chdir(tmp_path)
    output = _build_starter(root, starter, theme, language)
    files = a11y.html_files([output])
    assert files
    problems = [p for path in files for p in a11y.check_html(path.read_text(encoding="utf-8"), path.name)]
    assert not problems, "\n".join(problems)
    home = (output / "index.html").read_text(encoding="utf-8")
    direction = "rtl" if language == "fa" else "ltr"
    assert f'<html lang="{language}" dir="{direction}">' in home


def test_the_demo_site_passes_the_accessibility_checks():
    from tests.test_characterization_build import _build_demo_site

    output = _build_demo_site()
    problems = [p for path in a11y.html_files([output]) for p in a11y.check_html(path.read_text(encoding="utf-8"), path.name)]
    assert not problems, "\n".join(problems)


def test_body_headings_start_below_the_layout_title():
    from core.headings import outline_body_headings

    assert outline_body_headings("<h1>Hello World</h1>\n<p>x</p>", "Hello  world") == "<p>x</p>"
    assert outline_body_headings('<h1 id="a">Intro</h1><h2>Part</h2>', "Title") == '<h2 id="a">Intro</h2><h3>Part</h3>'
    assert outline_body_headings("<h1>T</h1><h1>Other</h1><h6>x</h6>", "T") == "<h2>Other</h2><h6>x</h6>"
    assert outline_body_headings("<h2>Only</h2>", "T") == "<h2>Only</h2>"
    assert outline_body_headings("<p>&lt;h1&gt;</p>", "T") == "<p>&lt;h1&gt;</p>"


# -- shop islands ---------------------------------------------------------------

COMMERCE = REPO_ROOT / "packages" / "wg-commerce" / "wg_commerce"


def test_shop_islands_name_their_controls_and_keep_focus():
    script = (COMMERCE / "islands" / "commerce.js").read_text(encoding="utf-8")
    # Every cart row's buttons and inputs say which product they are for.
    assert "remove.setAttribute('aria-label'" in script
    assert "quantity.setAttribute('aria-label'" in script
    # Removing a row moves focus to the cart list instead of losing it.
    assert "list.focus()" in script
    # The gallery tells screen readers which picture is shown.
    assert "setAttribute('aria-pressed', 'true')" in script
    cart = (COMMERCE / "templates" / "blocks" / "commerce" / "cart.html").read_text(encoding="utf-8")
    assert 'data-cart-list tabindex="-1"' in cart and 'data-cart-total role="status"' in cart
    status = (COMMERCE / "templates" / "blocks" / "commerce" / "order_status.html").read_text(encoding="utf-8")
    assert '<label class="wg-commerce-order-status__label" for="wg-order-status-input">' in status
    assert 'aria-live="polite"' in status
    product = (COMMERCE / "templates" / "layouts" / "product.html").read_text(encoding="utf-8")
    assert "aria-pressed=" in product
    # Status and feedback messages are announced.
    for name in ("cart.html", "checkout_button.html"):
        text = (COMMERCE / "templates" / "blocks" / "commerce" / name).read_text(encoding="utf-8")
        assert 'role="status" aria-live="polite"' in text, name


# -- studio ---------------------------------------------------------------------

STUDIO_TEMPLATES = REPO_ROOT / "packages" / "wg-studio" / "wg_studio" / "templates" / "wg_studio"


def _studio_colors() -> dict[str, str]:
    base = (STUDIO_TEMPLATES / "base.html").read_text(encoding="utf-8")
    found = dict(re.findall(r"--([a-z-]+):\s*#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", base))
    return {name: "#" + (value if len(value) == 6 else "".join(c * 2 for c in value)) for name, value in found.items()}


def test_studio_colours_meet_wcag_aa():
    colors = _studio_colors()
    for foreground in ("text", "muted", "accent", "danger", "ok", "warn"):
        for background in ("bg", "surface"):
            ratio = contrast(colors[foreground], colors[background])
            assert ratio >= 4.5, f"{foreground} on {background}: {ratio:.2f}"
    assert contrast(colors["accent-text"], colors["accent"]) >= 4.5
    assert contrast("#ffffff", colors["danger"]) >= 4.5  # danger buttons
    assert contrast(colors["danger"], colors["error-bg"]) >= 4.5
    assert contrast(colors["text"], colors["notice-bg"]) >= 4.5
    # Focus outlines (WCAG 2.2: 3:1 against what is next to them).
    for background in ("bg", "surface"):
        assert contrast(colors["focus"], background if background.startswith("#") else colors[background]) >= 3
    base = (STUDIO_TEMPLATES / "base.html").read_text(encoding="utf-8")
    assert "outline: 3px solid var(--focus)" in base and "prefers-reduced-motion" in base


def _studio_pages(product, variant, order, coupon) -> list[str]:
    return [
        "/studio/",
        "/studio/content/",
        "/studio/content/edit/?file=source/blog/first.md",
        "/studio/theme/",
        "/studio/trash/",
        "/studio/build/",
        "/studio/backup/",
        "/studio/products/",
        "/studio/products/new/",
        f"/studio/products/{product.pk}/",
        f"/studio/products/{product.pk}/delete/",
        f"/studio/variants/{variant.pk}/",
        f"/studio/products/{product.pk}/variants/new/",
        "/studio/media/",
        "/studio/payments/",
        "/studio/coupons/",
        "/studio/coupons/new/",
        f"/studio/coupons/{coupon.pk}/",
        "/studio/users/",
        "/studio/activity/",
        "/studio/orders/",
        f"/studio/orders/{order.order_id}/",
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("language", ["fa", "en"])
def test_every_studio_page_passes_the_accessibility_checks(site_dir, manual_order, settings, language):  # noqa: F811
    from wg_runtime.runtime.models import Coupon, Product
    from wg_studio.auth import make_owner

    (site_dir / "source" / "blog" / "first.md").write_text(
        "---\ntitle: First\n---\n\nHello.\n", encoding="utf-8"
    )
    make_owner("owner", PASSWORD)
    client = Client()
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
    anonymous = [client.get("/studio/login/")]
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("WG_STUDIO_SETUP_CODE", "code")
        patch.setattr("wg_studio.setup.owner_exists", lambda: False)
        anonymous.append(client.get("/studio/setup/"))
    from datetime import timedelta

    from django.utils import timezone
    from wg_studio.models import StudioInvite
    from wg_studio.users_views import _hash

    StudioInvite.objects.create(token_hash=_hash("tok"), role="editor", expires_at=timezone.now() + timedelta(days=1))
    anonymous.append(client.get("/studio/invite/tok/"))
    assert client.login(username="owner", password=PASSWORD)
    product = Product.objects.get(slug="desk-lamp")
    variant = product.variants.first()
    coupon = Coupon.objects.create(code="NOWRUZ", kind="percent", value="10", max_uses=5, note="Nowruz")
    problems: list[str] = []
    direction = "rtl" if language == "fa" else "ltr"
    pages = [(r.request["PATH_INFO"], r) for r in anonymous]
    pages += [(url, client.get(url)) for url in _studio_pages(product, variant, manual_order, coupon)]
    from wg_studio.auth import set_role

    editor = get_user_model().objects.create_user(username="ed", password=PASSWORD)
    set_role(editor, "editor")
    editor_client = Client()
    editor_client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
    assert editor_client.login(username="ed", password=PASSWORD)
    forbidden = editor_client.get("/studio/users/")
    assert forbidden.status_code == 403
    problems += a11y.check_html(forbidden.content.decode(), "/studio/users/ (editor)")
    for url, response in pages:
        assert response.status_code == 200, url
        html = response.content.decode()
        assert f'lang="{language}" dir="{direction}"' in html, url
        problems += a11y.check_html(html, url)
    assert not problems, "\n".join(problems)
