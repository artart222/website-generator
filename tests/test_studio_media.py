"""3.3: images uploaded in the studio for pages and products."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest
import yaml
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from wg_contracts import media as rules

from tests.test_studio import PASSWORD, _product, owner, owner_client, site_dir  # noqa: F401


def png_bytes(width: int = 2, height: int = 2) -> bytes:
    """A real, tiny PNG."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\xff\x00\x00" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 64
GIF = b"GIF89a" + b"\x00" * 32
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32
AVIF = b"\x00\x00\x00\x1cftypavif" + b"\x00" * 32
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


def _upload(name: str, data: bytes, content_type: str = "image/png") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type=content_type)


def _with_assets(site_dir: Path, asset_dirs: object = ("./source/assets",)) -> None:  # noqa: F811
    config_path = site_dir / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["build"]["asset_dirs"] = list(asset_dirs) if isinstance(asset_dirs, tuple) else asset_dirs
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")


# -- the shared rules ----------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "kind"),
    [(png_bytes(), "png"), (JPEG, "jpeg"), (GIF, "gif"), (WEBP, "webp"), (AVIF, "avif"), (SVG, None), (b"MZ\x90", None)],
)
def test_the_type_is_read_from_the_bytes(data, kind):
    assert rules.sniff(data[: rules.HEAD_BYTES]) == kind


def test_check_refuses_wrong_size_type_and_names():
    head = png_bytes()[:32]
    assert rules.check("photo.PNG", 100, head) == "png"
    assert rules.check("no-extension", 100, head) == "png"
    for name, size, data, code in [
        ("a.png", 0, head, "empty"),
        ("a.png", rules.DEFAULT_MAX_BYTES + 1, head, "size"),
        ("a.svg", 100, SVG[:32], "type"),
        ("a.png", 100, b"<?php echo 1; ?>", "type"),
        ("a.jpg", 100, head, "mismatch"),
        ("a.png.php", 100, head, "mismatch"),
    ]:
        with pytest.raises(rules.MediaError) as caught:
            rules.check(name, size, data)
        assert caught.value.code == code, name


def test_the_size_limit_comes_from_the_environment():
    assert rules.max_bytes({}) == rules.DEFAULT_MAX_BYTES
    assert rules.max_bytes({"WG_MEDIA_MAX_BYTES": "1000"}) == 1000
    assert rules.max_bytes({"WG_MEDIA_MAX_BYTES": "many"}) == rules.DEFAULT_MAX_BYTES
    assert rules.max_bytes({"WG_MEDIA_MAX_BYTES": "-4"}) == rules.DEFAULT_MAX_BYTES


@pytest.mark.parametrize(
    ("name", "stem"),
    [
        ("Tea Tray (front).JPG", "tea-tray-front"),
        ("../../etc/passwd.png", "passwd"),
        ("C:\\Users\\me\\Café crème.png", "cafe-creme"),
        ("سینی مسی.png", "image"),
        (".htaccess", "image"),
        ("", "image"),
        ("a" * 200 + ".png", "a" * 60),
    ],
)
def test_stored_names_are_safe_ascii(name, stem):
    assert rules.safe_stem(name) == stem
    assert rules.stored_name(name, "jpeg", "ab" * 32) == f"{stem}-{'ab' * 5}.jpg"


# -- the runtime's MediaAsset --------------------------------------------------


@pytest.mark.django_db
def test_media_asset_files_are_validated_and_safely_named(settings, tmp_path):
    from wg_runtime.runtime.models import MediaAsset

    settings.MEDIA_ROOT = str(tmp_path / "media")
    asset = MediaAsset(title="Lamp", file_name="lamp.png", media_file=_upload("Lamp photo.png", png_bytes()))
    asset.full_clean()
    asset.save()
    assert asset.media_file.name.startswith("runtime-media/lamp-photo-")
    assert asset.media_file.name.endswith(".png")
    assert (tmp_path / "media" / asset.media_file.name).is_file()

    for name, data, code in [("evil.svg", SVG, "media_type"), ("lamp.jpg", png_bytes(), "media_mismatch")]:
        bad = MediaAsset(title="Bad", file_name=name, media_file=_upload(name, data))
        with pytest.raises(ValidationError) as caught:
            bad.full_clean()
        assert caught.value.error_dict["media_file"][0].code == code


@pytest.mark.django_db
def test_media_asset_size_limit(settings, tmp_path, monkeypatch):
    from wg_runtime.runtime.models import MediaAsset

    monkeypatch.setenv("WG_MEDIA_MAX_BYTES", "50")
    bad = MediaAsset(title="Big", file_name="big.png", media_file=_upload("big.png", png_bytes(40, 40)))
    with pytest.raises(ValidationError) as caught:
        bad.full_clean()
    assert caught.value.error_dict["media_file"][0].code == "media_size"


# -- the studio ---------------------------------------------------------------


@pytest.mark.django_db
def test_media_page_uploads_into_the_site_assets(site_dir, owner_client):  # noqa: F811
    _with_assets(site_dir)
    response = owner_client.post("/studio/media/", {"image": _upload("Tea Tray.png", png_bytes()), "alt": ""})
    assert response.status_code == 302
    stored = list((site_dir / "source" / "assets" / "uploads").iterdir())
    assert len(stored) == 1
    name = stored[0].name
    assert name.startswith("tea-tray-") and name.endswith(".png")
    assert stored[0].read_bytes() == png_bytes()

    page = owner_client.get("/studio/media/").content.decode()
    assert f"/assets/uploads/{name}" in page
    thumb = owner_client.get(f"/studio/media/file/{name}")
    assert thumb.status_code == 200
    assert thumb["Content-Type"] == "image/png"
    assert thumb["X-Content-Type-Options"] == "nosniff"
    assert owner_client.get("/studio/media/file/..%2Fconfig.yaml").status_code == 404
    assert owner_client.get("/studio/media/file/.upload-x").status_code == 404
    assert Client().get(f"/studio/media/file/{name}").status_code == 302  # owner only

    # The same bytes again: the same file, nothing new.
    owner_client.post("/studio/media/", {"image": _upload("Tea Tray.png", png_bytes())})
    assert len(list((site_dir / "source" / "assets" / "uploads").iterdir())) == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("drawing.svg", SVG, "JPEG"),
        ("photo.jpg", png_bytes(), "جور نیست"),
        ("empty.png", b"", ""),
    ],
)
def test_media_page_refuses_bad_files_in_persian(site_dir, owner_client, name, data, message):  # noqa: F811
    _with_assets(site_dir)
    response = owner_client.post("/studio/media/", {"image": _upload(name, data)})
    assert response.status_code == 200
    assert message in response.content.decode()
    assert not (site_dir / "source" / "assets" / "uploads").exists() or not [
        p for p in (site_dir / "source" / "assets" / "uploads").iterdir() if not p.name.startswith(".")
    ]
    leftovers = list((site_dir / "source" / "assets" / "uploads").glob(".upload-*"))
    assert leftovers == []


@pytest.mark.django_db
def test_media_page_refuses_files_over_the_limit(site_dir, owner_client, monkeypatch):  # noqa: F811
    _with_assets(site_dir)
    monkeypatch.setenv("WG_MEDIA_MAX_BYTES", "64")
    response = owner_client.post("/studio/media/", {"image": _upload("big.png", png_bytes(40, 40))})
    assert "مگابایت" in response.content.decode()
    assert list((site_dir / "source" / "assets" / "uploads").iterdir()) == []


@pytest.mark.django_db
def test_no_assets_folder_means_no_uploads(site_dir, owner_client):  # noqa: F811
    _with_assets(site_dir, [])  # the fixture's build copies no assets
    response = owner_client.post("/studio/media/", {"image": _upload("a.png", png_bytes())})
    assert "build.asset_dirs" in response.content.decode()
    _with_assets(site_dir, ["../outside"])
    response = owner_client.post("/studio/media/", {"image": _upload("a.png", png_bytes())})
    assert "build.asset_dirs" in response.content.decode()
    assert not (site_dir.parent / "outside").exists()


@pytest.mark.django_db
def test_media_page_in_english(site_dir, owner_client, settings):  # noqa: F811
    _with_assets(site_dir)
    owner_client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    page = owner_client.get("/studio/media/").content.decode()
    assert "Upload an image" in page
    assert "No images yet." in page


@pytest.mark.django_db
def test_image_is_added_to_the_end_of_a_page(site_dir, owner_client):  # noqa: F811
    from wg_studio import content

    _with_assets(site_dir)
    page = site_dir / "source" / "blog" / "first.md"
    page.write_text("---\ntitle: First\n---\n\nHello.\n", encoding="utf-8")
    _meta, _body, digest = content.read(page)
    response = owner_client.post(
        "/studio/content/image/?file=source/blog/first.md",
        {"image": _upload("cup.png", png_bytes()), "alt": "A [tea] cup", "fingerprint": digest},
    )
    assert response.status_code == 302
    meta, body, _digest = content.read(page)
    assert meta["title"] == "First"
    name = next((site_dir / "source" / "assets" / "uploads").iterdir()).name
    assert body.rstrip("\n").endswith(f"Hello.\n\n![A tea cup](/assets/uploads/{name})")

    # A stale fingerprint: the file is left alone (the image itself is kept).
    owner_client.post(
        "/studio/content/image/?file=source/blog/first.md",
        {"image": _upload("other.png", png_bytes(3, 3)), "fingerprint": digest},
    )
    assert content.read(page)[1] == body
    assert owner_client.get("/studio/content/image/?file=source/blog/first.md").status_code == 405
    bad = owner_client.post("/studio/content/image/?file=../secret.md", {"image": _upload("a.png", png_bytes())})
    assert bad.status_code == 404


@pytest.mark.django_db
def test_bad_image_on_a_page_shows_why(site_dir, owner_client):  # noqa: F811
    _with_assets(site_dir)
    page = site_dir / "source" / "blog" / "first.md"
    page.write_text("---\ntitle: First\n---\n\nHello.\n", encoding="utf-8")
    response = owner_client.post(
        "/studio/content/image/?file=source/blog/first.md", {"image": _upload("x.svg", SVG)}, follow=True
    )
    assert "JPEG" in response.content.decode()
    response = owner_client.post("/studio/content/image/?file=source/blog/first.md", {}, follow=True)
    assert response.status_code == 200
    assert page.read_text(encoding="utf-8") == "---\ntitle: First\n---\n\nHello.\n"


def _product_collection(site_dir: Path) -> None:  # noqa: F811
    config_path = site_dir / "config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["content"]["collections"]["shop"] = {
        "path": "./source/shop", "type": "product", "model": "product", "route": {"prefix": "shop"},
    }
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (site_dir / "source" / "shop").mkdir()


@pytest.mark.django_db
def test_image_is_added_to_a_product_pages_pictures(site_dir, owner_client):  # noqa: F811
    from wg_studio import content

    _with_assets(site_dir)
    _product_collection(site_dir)
    page = site_dir / "source" / "shop" / "tray.md"
    page.write_text("---\ntitle: Tray\nimages:\n  - /assets/products/tray.svg\n---\n\nCopper.\n", encoding="utf-8")
    edit = owner_client.get("/studio/content/edit/?file=source/shop/tray.md").content.decode()
    assert 'enctype="multipart/form-data"' in edit
    digest = content.read(page)[2]
    owner_client.post(
        "/studio/content/image/?file=source/shop/tray.md",
        {"image": _upload("tray top.png", png_bytes()), "fingerprint": digest},
    )
    meta, body, _digest = content.read(page)
    name = next((site_dir / "source" / "assets" / "uploads").iterdir()).name
    assert meta["images"] == ["/assets/products/tray.svg", f"/assets/uploads/{name}"]
    assert body.strip() == "Copper."


@pytest.mark.django_db
def test_runtime_product_pictures(site_dir, owner_client):  # noqa: F811
    from wg_runtime.runtime.models import AuditEvent

    _with_assets(site_dir)
    product, _variant, _item = _product()
    url = f"/studio/products/{product.pk}/"
    assert "هنوز تصویری ندارد" in owner_client.get(url).content.decode()
    response = owner_client.post(f"{url}images/add/", {"image": _upload("Lamp.png", png_bytes())})
    assert response.status_code == 302
    product.refresh_from_db()
    name = next((site_dir / "source" / "assets" / "uploads").iterdir()).name
    assert product.metadata["images"] == [f"/assets/uploads/{name}"]
    assert f"/assets/uploads/{name}" in owner_client.get(url).content.decode()
    assert AuditEvent.objects.filter(action="studio.media_upload").exists()

    refused = owner_client.post(f"{url}images/add/", {"image": _upload("x.svg", SVG)}, follow=True)
    assert "JPEG" in refused.content.decode()
    product.refresh_from_db()
    assert len(product.metadata["images"]) == 1

    owner_client.post(f"{url}images/remove/", {"url": f"/assets/uploads/{name}"})
    product.refresh_from_db()
    assert product.metadata["images"] == []
    assert (site_dir / "source" / "assets" / "uploads" / name).is_file()  # the file stays


@pytest.mark.django_db
def test_runtime_product_pictures_reach_the_catalog_pages(site_dir, owner_client):  # noqa: F811
    from wg_commerce.catalog import normalize_product

    _with_assets(site_dir)
    product, _variant, _item = _product()
    owner_client.post(f"/studio/products/{product.pk}/images/add/", {"image": _upload("Lamp.png", png_bytes())})
    snapshot = Client().get("/catalog/snapshot").json()
    entry = next(item for item in snapshot["products"] if item["slug"] == "desk-lamp")
    page = normalize_product(entry, {"model": "product"}, lambda text: text)
    assert page is not None
    assert page["images"][0].startswith("/assets/uploads/lamp-")


# -- the built site -----------------------------------------------------------


@pytest.mark.django_db
def test_uploaded_images_are_published_by_the_build(tmp_path, monkeypatch, db):
    from core.bootstrap import bootstrap
    from core.project import Project
    from core.starters import scaffold_starter
    from utils.fs_manager import FileSystemManager
    from wg_studio import content
    from wg_studio.auth import make_owner

    root = tmp_path / "site"
    scaffold_starter(root, "store", FileSystemManager(), language="fa")
    monkeypatch.chdir(root)
    monkeypatch.setenv("WG_STUDIO_SITE_DIR", str(root))
    monkeypatch.setenv("WG_STUDIO_DATA_DIR", str(tmp_path / "studio-data"))
    make_owner("owner", PASSWORD)
    client = Client()
    assert client.login(username="owner", password=PASSWORD)

    product_file = root / "source" / "shop" / "sample-product.md"
    page_file = root / "source" / "pages" / "about-us.md"
    page_file.write_text("---\ntitle: About us\n---\n\nWe make trays.\n", encoding="utf-8")
    for file, name in [(product_file, "tray.png"), (page_file, "workshop.png")]:
        rel = file.relative_to(root).as_posix()
        response = client.post(
            f"/studio/content/image/?file={rel}",
            {"image": _upload(name, png_bytes(4 if name == "tray.png" else 5, 4)), "alt": "Workshop",
             "fingerprint": content.read(file)[2]},
        )
        assert response.status_code == 302, rel

    Project(bootstrap(str(root / "config.yaml"))).build()
    output = root / "output"
    uploads = sorted(path.name for path in (output / "assets" / "uploads").iterdir())
    assert len(uploads) == 2
    tray = next(name for name in uploads if name.startswith("tray-"))
    workshop = next(name for name in uploads if name.startswith("workshop-"))
    html = {path: path.read_text(encoding="utf-8") for path in output.rglob("*.html")}
    assert any(f"/assets/uploads/{tray}" in text and "<img" in text for text in html.values())
    assert any(f'<img alt="Workshop" src="/assets/uploads/{workshop}"' in text for text in html.values())
