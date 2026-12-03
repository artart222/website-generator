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


def _yaml_mapping(text: str) -> dict[str, Any]:
    import yaml

    if not text.strip():
        return {}
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise forms.ValidationError(_("This is not valid YAML.")) from exc
    if not isinstance(data, dict):
        raise forms.ValidationError(_("Write key: value lines (a YAML mapping)."))
    return data


class EntryForm(forms.Form):
    """Front matter fields, any other front matter as YAML, and the Markdown body."""

    title = forms.CharField(label=_("Title"), max_length=300)
    slug = forms.CharField(
        label=_("Slug"),
        required=False,
        max_length=200,
        help_text=_("The last part of the address. Leave empty to use the file name."),
    )
    summary = forms.CharField(label=_("Summary"), required=False, widget=forms.Textarea(attrs={"rows": 3}))
    date = forms.DateField(
        label=_("Date"), required=False, input_formats=["%Y-%m-%d"], help_text=_("Like 2026-12-04.")
    )
    draft = forms.BooleanField(label=_("Draft (not published)"), required=False)
    extra = forms.CharField(
        label=_("Other front matter (YAML)"),
        required=False,
        widget=forms.Textarea(attrs={"rows": 6, "dir": "ltr", "spellcheck": "false"}),
    )
    body = forms.CharField(
        label=_("Text (Markdown)"), required=False, widget=forms.Textarea(attrs={"rows": 22, "dir": "auto"})
    )
    fingerprint = forms.CharField(widget=forms.HiddenInput, required=False)

    def clean_extra(self) -> dict[str, Any]:
        data = _yaml_mapping(self.cleaned_data.get("extra", ""))
        clash = sorted(set(data) & {"title", "slug", "summary", "date", "draft"})
        if clash:
            raise forms.ValidationError(
                _("Use the fields above for: %(names)s") % {"names": ", ".join(clash)}
            )
        return data

    def front_matter(self, original: dict[str, Any]) -> dict[str, Any]:
        """The new front matter, keeping the original key order where possible."""
        data = self.cleaned_data
        known: dict[str, Any] = {"title": data["title"]}
        if data.get("slug") or "slug" in original:
            known["slug"] = data.get("slug", "")
        if data.get("summary") or "summary" in original:
            known["summary"] = data.get("summary", "")
        if data.get("date"):
            known["date"] = data["date"]
        if data.get("draft"):
            known["draft"] = True
        merged: dict[str, Any] = {}
        extra = data.get("extra") or {}
        for key in original:
            if key in known:
                merged[key] = known.pop(key)
            elif key in extra:
                merged[key] = extra.pop(key)
        merged.update(known)
        merged.update(extra)
        return merged


class NewEntryForm(forms.Form):
    collection = forms.ChoiceField(label=_("Collection"))
    title = forms.CharField(label=_("Title"), max_length=300)
    slug = forms.CharField(label=_("Slug"), required=False, max_length=200)

    def __init__(self, *args: Any, choices: list[tuple[str, str]] | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["collection"].choices = choices or []
