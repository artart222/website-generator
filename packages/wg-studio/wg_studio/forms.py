from __future__ import annotations

from typing import Any, ClassVar

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils.translation import gettext_lazy as _

from .auth import is_owner


class OwnerLoginForm(AuthenticationForm):
    """Only the owner may sign in to the studio."""

    error_messages: ClassVar[dict[str, Any]] = {
        **AuthenticationForm.error_messages,
        "not_owner": _("This account cannot use the studio."),
    }

    def confirm_login_allowed(self, user: Any) -> None:
        super().confirm_login_allowed(user)
        if not is_owner(user):
            raise forms.ValidationError(self.error_messages["not_owner"], code="not_owner")
