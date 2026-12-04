"""Studio first run: the owner picks a password with the one-time setup code (item 2.2)."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from wg_runtime.runtime.models import AuditEvent
from wg_studio import setup
from wg_studio.auth import OWNER_GROUP, make_owner

from tests.test_studio import PASSWORD, site_dir  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db

CODE = "Xq7-one-time-setup-code"
NEW_PASSWORD = "a-fresh-owner-passphrase-77"


@pytest.fixture(autouse=True)
def _setup_code(monkeypatch, tmp_path, site_dir):  # noqa: F811
    path = tmp_path / "studio_setup_code"
    path.write_text(CODE + "\n", encoding="utf-8")
    monkeypatch.delenv("WG_STUDIO_SETUP_CODE", raising=False)
    monkeypatch.setenv("WG_STUDIO_SETUP_CODE_FILE", str(path))
    monkeypatch.setenv("WG_STUDIO_LOGIN_MAX_FAILURES", "3")
    monkeypatch.setenv("WG_STUDIO_LOGIN_IP_MAX_FAILURES", "50")
    monkeypatch.delenv("WG_NUM_PROXIES", raising=False)


def _post(client: Client, **fields: str):
    data = {"code": CODE, "username": "owner", "password1": NEW_PASSWORD, "password2": NEW_PASSWORD}
    data.update(fields)
    return client.post("/studio/setup/", data, REMOTE_ADDR="198.51.100.9")


def test_first_run_creates_the_owner_signs_in_and_closes_for_good():
    client = Client()
    page = client.get("/studio/login/")
    assert "/studio/setup/" in page.content.decode()
    form = client.get("/studio/setup/")
    assert form.status_code == 200
    html = form.content.decode()
    assert 'lang="fa"' in html and 'dir="rtl"' in html
    assert "کد راه‌اندازی" in html and 'autocomplete="new-password"' in html

    response = _post(client)
    assert response.status_code == 302 and response.url == "/studio/"
    owner = get_user_model().objects.get(username="owner")
    assert owner.check_password(NEW_PASSWORD)
    assert owner.groups.filter(name=OWNER_GROUP).exists()
    assert client.get("/studio/").status_code == 200  # signed in
    assert AuditEvent.objects.filter(action="studio.owner_created").exists()

    # Closed: the page sends everyone to the sign-in page, the code is useless.
    assert setup.needs_setup() is False
    other = Client()
    assert other.get("/studio/setup/").status_code == 302
    again = _post(other, username="intruder")
    assert again.status_code == 302 and again.url == "/studio/login/"
    assert not get_user_model().objects.filter(username="intruder").exists()
    assert "/studio/setup/" not in other.get("/studio/login/").content.decode()


def test_wrong_code_is_refused_and_counted_until_locked():
    client = Client()
    for _ in range(2):
        response = _post(client, code="wrong")
        assert response.status_code == 400
        assert "کد راه‌اندازی درست نیست" in response.content.decode()
    locked = _post(client, code="wrong")
    assert locked.status_code == 429
    # Even the right code is refused while locked.
    assert _post(client).status_code == 429
    assert not get_user_model().objects.filter(username="owner").exists()


def test_password_rules_and_confirmation_apply():
    client = Client()
    short = _post(client, password1="short", password2="short")
    assert short.status_code == 400
    mismatch = _post(client, password2="something-else-entirely-9")
    assert mismatch.status_code == 400
    assert "یکسان نیستند" in mismatch.content.decode()
    assert not get_user_model().objects.filter(username="owner").exists()


def test_an_existing_account_name_cannot_be_taken_over():
    get_user_model().objects.create_superuser("admin", password="admin-long-password-123")
    # A superuser does not close the setup; only an owner does.
    assert setup.needs_setup() is True
    response = _post(Client(), username="admin")
    assert response.status_code == 400
    assert get_user_model().objects.get(username="admin").check_password("admin-long-password-123")


def test_no_setup_without_a_code_or_with_an_owner(monkeypatch):
    monkeypatch.delenv("WG_STUDIO_SETUP_CODE_FILE")
    assert setup.needs_setup() is False
    assert Client().get("/studio/setup/").status_code == 302
    monkeypatch.setenv("WG_STUDIO_SETUP_CODE", CODE)
    assert setup.needs_setup() is True
    assert setup.code_matches(f"  {CODE} ") is True and setup.code_matches("nope") is False
    make_owner("owner", PASSWORD)
    assert setup.needs_setup() is False


def test_setup_page_in_english(settings):
    client = Client()
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    html = client.get("/studio/setup/").content.decode()
    assert 'lang="en"' in html and "Setup code" in html
