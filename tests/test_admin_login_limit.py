"""Runtime ``/admin/`` sign-in attempt limit (item 0.7): the studio's design, its own table."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.utils import timezone
from wg_contracts import login_limits
from wg_runtime.runtime.models import AdminLoginThrottle, AuditEvent

pytestmark = pytest.mark.django_db

PASSWORD = "correct horse battery staple 42"


@pytest.fixture(autouse=True)
def _limits(monkeypatch):
    for name in ("MAX_FAILURES", "IP_MAX_FAILURES", "WINDOW", "LOCKOUT"):
        monkeypatch.delenv(f"WG_STUDIO_LOGIN_{name}", raising=False)
    monkeypatch.setenv("WG_ADMIN_LOGIN_MAX_FAILURES", "3")
    monkeypatch.setenv("WG_ADMIN_LOGIN_IP_MAX_FAILURES", "5")
    monkeypatch.setenv("WG_ADMIN_LOGIN_WINDOW", "600")
    monkeypatch.setenv("WG_ADMIN_LOGIN_LOCKOUT", "900")
    monkeypatch.delenv("WG_NUM_PROXIES", raising=False)
    get_user_model().objects.create_superuser("admin", "admin@example.com", PASSWORD)


def _login(client: Client, password: str, *, username: str = "admin", ip: str = "203.0.113.7", **extra):
    return client.post(
        "/admin/login/?next=/admin/", {"username": username, "password": password}, REMOTE_ADDR=ip, **extra
    )


def test_get_shows_the_normal_admin_login():
    response = Client().get("/admin/login/")
    assert response.status_code == 200
    assert 'name="password"' in response.content.decode()


def test_right_password_signs_in_and_clears_the_count():
    client = Client()
    assert _login(client, "wrong").status_code == 200
    assert AdminLoginThrottle.objects.filter(scope="account", key="admin").exists()
    response = _login(client, PASSWORD)
    assert response.status_code == 302 and response["Location"] == "/admin/"
    assert not AdminLoginThrottle.objects.exists()


def test_account_is_locked_even_with_the_right_password():
    client = Client()
    for _ in range(2):
        assert _login(client, "wrong").status_code == 200
    response = _login(client, "wrong")
    assert response.status_code == 429
    assert "Too many failed sign-ins. Try again in 15 minutes." in response.content.decode()
    other = Client()
    assert _login(other, PASSWORD, ip="198.51.100.9").status_code == 429
    assert "_auth_user_id" not in other.session
    actions = list(AuditEvent.objects.values_list("action", flat=True))
    assert actions.count("admin.login_failed") == 3
    assert "admin.login_locked" in actions and "admin.login_blocked" in actions
    locked = AuditEvent.objects.get(action="admin.login_locked")
    assert locked.actor == "admin" and locked.metadata["source"] == "admin"
    assert locked.metadata["ip"] == "203.0.113.7" and locked.metadata["scope"] == "account"


def test_persian_message():
    client = Client()
    client.cookies["django_language"] = "fa"
    for _ in range(3):
        response = _login(client, "wrong", HTTP_ACCEPT_LANGUAGE="fa")
    assert response.status_code == 429
    assert "ورودهای ناموفق زیاد بود" in response.content.decode()


def test_ip_is_limited_across_accounts_and_lockout_expires():
    client = Client()
    for number in range(5):
        _login(client, "wrong", username=f"guess{number}")
    assert _login(client, PASSWORD).status_code == 429
    assert _login(Client(), PASSWORD, ip="198.51.100.9").status_code == 302
    AdminLoginThrottle.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
    assert _login(client, PASSWORD).status_code == 302


def test_studio_settings_are_the_fallback(monkeypatch):
    for name in ("MAX_FAILURES", "IP_MAX_FAILURES"):
        monkeypatch.delenv(f"WG_ADMIN_LOGIN_{name}")
    monkeypatch.setenv("WG_STUDIO_LOGIN_MAX_FAILURES", "2")
    client = Client()
    _login(client, "wrong")
    assert _login(client, "wrong").status_code == 429


def test_zero_turns_the_limit_off(monkeypatch):
    monkeypatch.setenv("WG_ADMIN_LOGIN_MAX_FAILURES", "0")
    monkeypatch.setenv("WG_ADMIN_LOGIN_IP_MAX_FAILURES", "0")
    client = Client()
    for _ in range(6):
        assert _login(client, "wrong").status_code == 200
    assert _login(client, PASSWORD).status_code == 302


def test_admin_unlock_command():
    for _ in range(3):
        _login(Client(), "wrong")
    assert _login(Client(), PASSWORD, ip="198.51.100.9").status_code == 429
    with pytest.raises(CommandError):
        call_command("admin_unlock")
    call_command("admin_unlock", "--user", "Admin")
    assert _login(Client(), PASSWORD, ip="198.51.100.9").status_code == 302
    for _ in range(5):
        _login(Client(), "wrong", username="x", ip="192.0.2.1")
    call_command("admin_unlock", "--ip", "192.0.2.1")
    assert not AdminLoginThrottle.objects.filter(scope="ip", key="192.0.2.1").exists()
    _login(Client(), "wrong")
    call_command("admin_unlock", "--all")
    assert not AdminLoginThrottle.objects.exists()


def test_limits_and_client_ip_helpers():
    env = {"A_MAX_FAILURES": "7", "B_MAX_FAILURES": "9", "B_WINDOW": "60", "A_LOCKOUT": "bad"}
    limits = login_limits.Limits.from_env(("A_", "B_"), env)
    assert limits.account_failures == 7
    assert limits.ip_failures == 20
    assert limits.window == timedelta(seconds=60)
    assert limits.lockout == timedelta(seconds=900)
    meta = {"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "1.1.1.1, 2.2.2.2"}
    assert login_limits.client_ip(meta, {}) == "10.0.0.1"
    assert login_limits.client_ip(meta, {"WG_NUM_PROXIES": "1"}) == "2.2.2.2"
    assert login_limits.client_ip(meta, {"WG_NUM_PROXIES": "5"}) == "1.1.1.1"
    assert login_limits.client_ip({"REMOTE_ADDR": "nope"}, {}) == "unknown"
