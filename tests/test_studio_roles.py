"""Studio roles, invites and the activity log (Phase 5)."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from wg_studio.auth import (
    ROLE_EDITOR,
    ROLE_ORDERS,
    ROLE_OWNER,
    can,
    is_owner,
    make_owner,
    set_role,
    studio_role,
)
from wg_studio.models import StudioAuditEvent, StudioInvite

from tests.test_studio import PASSWORD, manual_order, owner, owner_client, site_dir  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db


def _member(username: str, role: str) -> Client:
    user = get_user_model().objects.create_user(username=username, password=PASSWORD)
    set_role(user, role)
    client = Client()
    response = client.post("/studio/login/", {"username": username, "password": PASSWORD})
    assert response.status_code == 302, response.content.decode()[:500]
    return client


def _actions() -> list[str]:
    return list(StudioAuditEvent.objects.values_list("action", flat=True))


def test_roles_and_capabilities(owner):  # noqa: F811
    editor = get_user_model().objects.create_user(username="ed", password=PASSWORD)
    set_role(editor, ROLE_EDITOR)
    assert studio_role(owner) == ROLE_OWNER and is_owner(owner)
    assert studio_role(editor) == ROLE_EDITOR and not is_owner(editor)
    assert can(editor, "content") and not can(editor, "orders") and not can(editor, "owner")
    set_role(editor, ROLE_ORDERS)  # exactly one role
    assert studio_role(editor) == ROLE_ORDERS and can(editor, "orders") and not can(editor, "content")
    nobody = get_user_model().objects.create_user(username="nobody", password=PASSWORD)
    assert studio_role(nobody) is None


def test_the_editor_works_on_content_only(site_dir, manual_order):  # noqa: F811
    client = _member("ed", ROLE_EDITOR)
    for url in ("/studio/", "/studio/content/", "/studio/media/", "/studio/trash/", "/studio/build/"):
        assert client.get(url).status_code == 200, url
    for url in ("/studio/orders/", f"/studio/orders/{manual_order.order_id}/", "/studio/products/",
                "/studio/coupons/", "/studio/payments/", "/studio/theme/", "/studio/backup/",
                "/studio/users/", "/studio/activity/"):
        response = client.get(url)
        assert response.status_code == 403, url
        assert "دسترسی ندارید" in response.content.decode()
    assert client.post("/studio/publish/start/", {"target": "x"}).status_code == 403
    nav = client.get("/studio/").content.decode()
    assert "/studio/content/" in nav and "/studio/orders/" not in nav and "/studio/users/" not in nav
    assert "فقط مالک می‌تواند منتشر کند" in client.get("/studio/build/").content.decode()


def test_the_order_manager_sees_orders_only(site_dir, manual_order):  # noqa: F811
    client = _member("om", ROLE_ORDERS)
    assert client.get("/studio/orders/").status_code == 200
    assert client.get(f"/studio/orders/{manual_order.order_id}/").status_code == 200
    for url in ("/studio/content/", "/studio/media/", "/studio/build/", "/studio/products/", "/studio/users/"):
        assert client.get(url).status_code == 403, url
    response = client.post(f"/studio/orders/{manual_order.order_id}/action/", {"action": "confirm_payment"})
    assert response.status_code in (200, 302)


def test_accounts_without_a_role_cannot_sign_in(site_dir):  # noqa: F811
    get_user_model().objects.create_user(username="nobody", password=PASSWORD)
    response = Client().post("/studio/login/", {"username": "nobody", "password": PASSWORD})
    assert response.status_code == 200 and "_auth_user_id" not in Client().session


def test_the_sign_in_limit_applies_to_every_role(site_dir, monkeypatch):  # noqa: F811
    monkeypatch.setenv("WG_STUDIO_LOGIN_MAX_FAILURES", "3")
    user = get_user_model().objects.create_user(username="ed", password=PASSWORD)
    set_role(user, ROLE_EDITOR)
    client = Client()
    statuses = [client.post("/studio/login/", {"username": "ed", "password": "wrong"}).status_code for _ in range(3)]
    assert statuses[-1] == 429
    assert client.post("/studio/login/", {"username": "ed", "password": PASSWORD}).status_code == 429
    assert "studio.login_locked" in _actions()


def _invite(owner_client: Client, role: str, note: str = "") -> str:  # noqa: F811
    response = owner_client.post("/studio/users/invite/", {"role": role, "note": note})
    assert response.status_code == 200
    match = re.search(r'value="(http://testserver/studio/invite/[^"]+)"', response.content.decode())
    assert match, "the invite link is shown once"
    return match.group(1).removeprefix("http://testserver")


def test_an_invite_adds_a_user_with_its_role_once(site_dir, owner_client):  # noqa: F811
    path = _invite(owner_client, ROLE_EDITOR, "Sara")
    token = path.rstrip("/").rsplit("/", 1)[-1]
    invite = StudioInvite.objects.get()
    assert token not in invite.token_hash and len(invite.token_hash) == 64  # only a hash is stored
    guest = Client()
    page = guest.get(path)
    assert page.status_code == 200 and "ویراستار" in page.content.decode()
    response = guest.post(path, {"username": "sara", "password1": "a-long-editor-pass-77", "password2": "a-long-editor-pass-77"})
    assert response.status_code == 302
    sara = get_user_model().objects.get(username="sara")
    assert studio_role(sara) == ROLE_EDITOR
    assert guest.get("/studio/content/").status_code == 200  # signed in
    assert Client().get(path).status_code == 404  # used
    assert {"studio.invite_create", "studio.invite_accept"} <= set(_actions())


def test_expired_revoked_and_wrong_invites_are_refused_and_limited(site_dir, owner_client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("WG_STUDIO_LOGIN_MAX_FAILURES", "3")
    monkeypatch.setenv("WG_STUDIO_LOGIN_IP_MAX_FAILURES", "50")
    expired = _invite(owner_client, ROLE_ORDERS)
    StudioInvite.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert Client().get(expired).status_code == 404
    revoked = _invite(owner_client, ROLE_ORDERS)
    pending = StudioInvite.objects.filter(expires_at__gt=timezone.now()).get()
    assert owner_client.post(f"/studio/users/invites/{pending.pk}/revoke/").status_code == 302
    assert Client().get(revoked).status_code == 404
    assert Client().get("/studio/invite/guessed-token/").status_code == 429  # third failure locks
    good = _invite(owner_client, ROLE_ORDERS)
    assert Client().get(good).status_code == 429  # locked, even with a good link


def test_the_owner_changes_roles_and_turns_accounts_off(site_dir, owner, owner_client):  # noqa: F811
    editor_client = _member("ed", ROLE_EDITOR)
    ed = get_user_model().objects.get(username="ed")
    assert owner_client.post(f"/studio/users/{ed.pk}/role/", {f"u{ed.pk}-role": ROLE_ORDERS}).status_code == 302
    assert studio_role(get_user_model().objects.get(pk=ed.pk)) == ROLE_ORDERS
    assert editor_client.get("/studio/content/").status_code == 403
    owner_client.post(f"/studio/users/{ed.pk}/active/")
    assert not get_user_model().objects.get(pk=ed.pk).is_active
    assert editor_client.get("/studio/orders/").status_code == 302  # signed out
    assert {"studio.user_role", "studio.user_active"} <= set(_actions())
    page = owner_client.get("/studio/users/").content.decode()
    assert "ed" in page and "مدیر سفارش‌ها" in page


def test_nobody_removes_the_last_owner_or_changes_themselves(site_dir, owner, owner_client):  # noqa: F811
    owner_client.post(f"/studio/users/{owner.pk}/role/", {f"u{owner.pk}-role": ROLE_EDITOR})
    owner_client.post(f"/studio/users/{owner.pk}/active/")
    owner.refresh_from_db()
    assert is_owner(owner) and owner.is_active
    second, _ = make_owner("second", PASSWORD)
    other = Client()
    assert other.login(username="second", password=PASSWORD)
    # second may demote the first owner (two owners), but then not themselves.
    assert other.post(f"/studio/users/{owner.pk}/role/", {f"u{owner.pk}-role": ROLE_EDITOR}).status_code == 302
    assert studio_role(get_user_model().objects.get(pk=owner.pk)) == ROLE_EDITOR
    other.post(f"/studio/users/{second.pk}/active/")
    assert get_user_model().objects.get(pk=second.pk).is_active


def test_the_activity_log_records_who_did_what(site_dir, owner_client):  # noqa: F811
    editor = _member("ed", ROLE_EDITOR)
    (site_dir / "source" / "blog" / "first.md").write_text("---\ntitle: First\n---\n\nHi.\n", encoding="utf-8")
    page = editor.get("/studio/content/edit/?file=source/blog/first.md")
    fingerprint = page.context["form"].initial["fingerprint"]
    editor.post("/studio/content/edit/?file=source/blog/first.md",
                {"title": "First", "body": "Edited.", "fingerprint": fingerprint, "action": "save"})
    saved = StudioAuditEvent.objects.get(action="studio.content_save")
    assert saved.actor == "ed" and saved.metadata["file"] == "source/blog/first.md"
    assert StudioAuditEvent.objects.filter(action="studio.login", actor="ed").exists()
    log = owner_client.get("/studio/activity/?actor=ed").content.decode()
    assert "studio.content_save" in log
    assert "studio.login" in log


def test_the_activity_log_works_without_the_shop(site_dir, monkeypatch):  # noqa: F811
    from wg_runtime.runtime.models import AuditEvent
    from wg_studio import audit, nav

    monkeypatch.setattr(nav, "shop_enabled", lambda: False)
    audit.record("someone", "studio.test", "Standalone.", {"x": 1})
    assert StudioAuditEvent.objects.get(action="studio.test").metadata == {"source": "studio", "x": 1}
    assert not AuditEvent.objects.filter(action="studio.test").exists()
