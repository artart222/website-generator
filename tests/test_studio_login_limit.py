"""Studio sign-in rate limit: per IP address and per account, audited, fa/en."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from wg_runtime.runtime.models import AuditEvent
from wg_studio.auth import make_owner
from wg_studio.models import LoginThrottle

from tests.test_studio import PASSWORD, site_dir  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _limits(monkeypatch, site_dir):  # noqa: F811
    monkeypatch.setenv("WG_STUDIO_LOGIN_MAX_FAILURES", "3")
    monkeypatch.setenv("WG_STUDIO_LOGIN_IP_MAX_FAILURES", "5")
    monkeypatch.setenv("WG_STUDIO_LOGIN_WINDOW", "600")
    monkeypatch.setenv("WG_STUDIO_LOGIN_LOCKOUT", "900")
    monkeypatch.delenv("WG_NUM_PROXIES", raising=False)
    make_owner("owner", PASSWORD)


def _login(client: Client, password: str, *, username: str = "owner", ip: str = "203.0.113.7", **extra):
    return client.post("/studio/login/", {"username": username, "password": password}, REMOTE_ADDR=ip, **extra)


def test_account_is_locked_after_failures_even_with_the_right_password():
    client = Client()
    for _ in range(2):
        assert _login(client, "wrong").status_code == 200
    response = _login(client, "wrong")
    assert response.status_code == 429
    text = response.content.decode()
    assert "ورودهای ناموفق زیاد بود" in text
    assert "۱۵ دقیقهٔ دیگر" in text
    # The right password from another address is refused too while locked.
    response = _login(Client(), PASSWORD, ip="198.51.100.9")
    assert response.status_code == 429
    assert "_auth_user_id" not in Client().session
    actions = list(AuditEvent.objects.values_list("action", flat=True))
    assert actions.count("studio.login_failed") == 3
    assert "studio.login_locked" in actions
    assert "studio.login_blocked" in actions
    locked = AuditEvent.objects.get(action="studio.login_locked")
    assert locked.actor == "owner"
    assert locked.metadata["ip"] == "203.0.113.7"
    assert locked.metadata["scope"] == "account"


def test_lockout_ends_and_success_clears_the_count():
    client = Client()
    for _ in range(3):
        _login(client, "wrong")
    LoginThrottle.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
    response = _login(client, PASSWORD)
    assert response.status_code == 302 and response["Location"] == "/studio/"
    assert not LoginThrottle.objects.exists()


def test_ip_is_limited_across_accounts():
    client = Client()
    for number in range(5):
        _login(client, "wrong", username=f"guess{number}")
    response = _login(client, PASSWORD)  # the owner from the same address
    assert response.status_code == 429
    assert _login(Client(), PASSWORD, ip="198.51.100.9").status_code == 302


def test_failures_outside_the_window_are_forgotten():
    client = Client()
    for _ in range(2):
        _login(client, "wrong")
    LoginThrottle.objects.update(
        first_failure_at=timezone.now() - timedelta(hours=1), last_failure_at=timezone.now() - timedelta(hours=1)
    )
    assert _login(client, "wrong").status_code == 200  # only one failure in the window now


def test_forwarded_address_is_used_behind_a_trusted_proxy(monkeypatch):
    monkeypatch.setenv("WG_NUM_PROXIES", "1")
    client = Client()
    for _ in range(5):
        _login(client, "wrong", username="x", ip="10.0.0.2", HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.50")
    assert LoginThrottle.objects.get(scope="ip").key == "203.0.113.50"
    # Another client behind the same proxy is not locked.
    assert _login(client, PASSWORD, ip="10.0.0.2", HTTP_X_FORWARDED_FOR="203.0.113.51").status_code == 302


def test_english_message_and_zero_turns_the_limit_off(monkeypatch):
    client = Client()
    client.cookies["django_language"] = "en"
    for _ in range(3):
        response = _login(client, "wrong")
    assert "Too many failed sign-ins. Try again in 15 minutes." in response.content.decode()
    LoginThrottle.objects.all().delete()
    monkeypatch.setenv("WG_STUDIO_LOGIN_MAX_FAILURES", "0")
    monkeypatch.setenv("WG_STUDIO_LOGIN_IP_MAX_FAILURES", "0")
    for _ in range(6):
        assert _login(client, "wrong").status_code == 200
    assert _login(client, PASSWORD).status_code == 302


def test_unlock_command():
    for _ in range(3):
        _login(Client(), "wrong")
    assert _login(Client(), PASSWORD).status_code == 429
    call_command("studio_unlock", "--user", "Owner")
    assert _login(Client(), PASSWORD, ip="198.51.100.9").status_code == 302
