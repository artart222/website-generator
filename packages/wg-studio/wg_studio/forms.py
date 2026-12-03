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


class SiteSettingsForm(forms.Form):
    name = forms.CharField(label=_("Site name"), max_length=200)
    language = forms.ChoiceField(
        label=_("Site language"), choices=[("fa", "فارسی (fa)"), ("en", "English (en)")]
    )
    direction = forms.ChoiceField(
        label=_("Text direction"),
        choices=[("auto", _("From the language")), ("rtl", _("Right to left")), ("ltr", _("Left to right"))],
    )
    currency_display = forms.ChoiceField(
        label=_("Show IRR prices in"),
        choices=[("auto", _("From the language (rial for Persian)")), ("rial", _("Rial")),
                 ("toman", _("Toman")), ("code", _("Currency code"))],
    )
    theme = forms.ChoiceField(label=_("Theme"))

    def __init__(self, *args: Any, themes: list[str] | None = None, languages: list[str] | None = None,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["theme"].choices = [(name, name) for name in themes or []]
        choices = list(self.fields["language"].choices)
        for code in languages or []:
            if code and code not in {value for value, _label in choices}:
                choices.append((code, code))
        self.fields["language"].choices = choices


class ThemeTokensForm(forms.Form):
    """The theme's preset and one field per design token (colors get a color picker)."""

    preset = forms.ChoiceField(label=_("Preset"))

    def __init__(self, *args: Any, presets: list[str], tokens: dict[str, dict[str, str]], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        from .theme import HEX_COLOR

        self.fields["preset"].choices = [(name, name) for name in presets]
        self.groups: list[tuple[str, list[str]]] = []
        for group, values in tokens.items():
            names = []
            for key, value in values.items():
                name = f"token__{group}__{key}"
                if group == "colors" and HEX_COLOR.match(value):
                    widget = forms.TextInput(attrs={"type": "color"})
                    full = value if len(value) == 7 else "#" + "".join(ch * 2 for ch in value[1:])
                    self.initial.setdefault(name, full.lower())
                else:
                    widget = forms.TextInput(attrs={"dir": "ltr"})
                    self.initial.setdefault(name, value)
                self.fields[name] = forms.CharField(label=key, max_length=200, widget=widget)
                names.append(name)
            self.groups.append((group, names))

    def clean(self) -> dict[str, Any]:
        from .theme import valid_token

        data = super().clean() or {}
        for name, value in list(data.items()):
            if name.startswith("token__") and not valid_token(str(value)):
                self.add_error(name, _("Use a plain CSS value (no ; { } < > or comments)."))
        return data

    def tokens(self) -> dict[str, dict[str, str]]:
        result: dict[str, dict[str, str]] = {}
        for name, value in self.cleaned_data.items():
            if name.startswith("token__"):
                _prefix, group, key = name.split("__", 2)
                result.setdefault(group, {})[key] = str(value).strip()
        return result
