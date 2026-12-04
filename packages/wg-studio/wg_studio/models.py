"""Studio data: build and publish runs, sign-in limits, invites and the activity log."""

from __future__ import annotations

from django.db import models
from wg_contracts.django_sites import SiteScopedModel


class StudioRun(SiteScopedModel):
    KIND_BUILD = "build"
    KIND_PUBLISH = "publish"
    KIND_CHOICES = [(KIND_BUILD, "build"), (KIND_PUBLISH, "publish")]

    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_SUCCEEDED = "succeeded"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_QUEUED, "queued"),
        (STATUS_RUNNING, "running"),
        (STATUS_SUCCEEDED, "succeeded"),
        (STATUS_FAILED, "failed"),
    ]

    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_BUILD)
    target = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_QUEUED)
    log = models.TextField(blank=True)
    url = models.CharField(max_length=500, blank=True)
    actor = models.CharField(max_length=192, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"{self.kind} #{self.pk} ({self.status})"

    @property
    def is_active(self) -> bool:
        return self.status in {self.STATUS_QUEUED, self.STATUS_RUNNING}

    @property
    def duration(self) -> float | None:
        if self.started_at and self.finished_at:
            return float((self.finished_at - self.started_at).total_seconds())
        return None


class LoginThrottle(models.Model):
    """Failed studio sign-ins of one IP address or one account (sign-in rate limit)."""

    SCOPE_IP = "ip"
    SCOPE_ACCOUNT = "account"
    SCOPE_CHOICES = [(SCOPE_IP, "ip"), (SCOPE_ACCOUNT, "account")]

    scope = models.CharField(max_length=16, choices=SCOPE_CHOICES)
    key = models.CharField(max_length=191)
    failures = models.PositiveIntegerField(default=0)
    first_failure_at = models.DateTimeField(null=True, blank=True)
    last_failure_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["scope", "key"], name="wg_studio_login_throttle_scope_key")]

    def __str__(self) -> str:
        return f"{self.scope}:{self.key} ({self.failures})"


class StudioInvite(models.Model):
    """A one-time link the owner sends to add a user with a role.

    Only a SHA-256 of the token is stored; the link is shown once.
    """

    token_hash = models.CharField(max_length=64, unique=True)
    role = models.CharField(max_length=16)
    note = models.CharField(max_length=200, blank=True)
    created_by = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    used_by = models.CharField(max_length=150, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"invite #{self.pk} ({self.role})"


class StudioAuditEvent(SiteScopedModel):
    """One studio action: sign-ins, content, shop and user changes."""

    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-timestamp", "-pk"]

    def __str__(self) -> str:
        return f"{self.action} by {self.actor or '-'}"
