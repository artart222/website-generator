from __future__ import annotations

from typing import Any, ClassVar

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils.translation import gettext_lazy as _

from .auth import is_studio_user


class OwnerLoginForm(AuthenticationForm):
    """Only accounts with a studio role (owner, editor, order manager) may sign in."""

    error_messages: ClassVar[dict[str, Any]] = {
        **AuthenticationForm.error_messages,
        "not_owner": _("This account cannot use the studio."),
    }

    def confirm_login_allowed(self, user: Any) -> None:
        super().confirm_login_allowed(user)
        if not is_studio_user(user):
            raise forms.ValidationError(self.error_messages["not_owner"], code="not_owner")


class AccountForm(forms.Form):
    """A new studio account: user name and a password (twice)."""

    username = forms.CharField(label=_("Username"), max_length=150, strip=True)
    password1 = forms.CharField(label=_("New password"), strip=False, widget=forms.PasswordInput)
    password2 = forms.CharField(label=_("New password again"), strip=False, widget=forms.PasswordInput)

    def clean_username(self) -> str:
        from django.contrib.auth import get_user_model

        username = str(self.cleaned_data["username"])
        user_model = get_user_model()
        field = user_model._meta.get_field(user_model.USERNAME_FIELD)
        for validator in field.validators:
            validator(username)
        if user_model.objects.filter(username=username).exists():
            raise forms.ValidationError(_("An account with this name already exists. Choose another name."))
        return username

    def clean(self) -> dict[str, Any]:
        from django.contrib.auth import get_user_model
        from django.contrib.auth.password_validation import validate_password

        data = super().clean() or {}
        first, second = data.get("password1"), data.get("password2")
        if first and second and first != second:
            self.add_error("password2", _("The two passwords are not the same."))
        elif first and data.get("username"):
            user = get_user_model()(username=data["username"])
            try:
                validate_password(first, user)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return data



class OwnerSetupForm(AccountForm):
    """First run: the setup code, the owner's user name and a new password."""

    code = forms.CharField(label=_("Setup code"), strip=True, max_length=200)
    field_order: ClassVar[list[str]] = ["code", "username", "password1", "password2"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["username"].initial = "owner"


class InviteForm(forms.Form):
    """The owner invites someone with a role."""

    role = forms.ChoiceField(label=_("Role"), choices=())
    note = forms.CharField(
        label=_("Who is it for? (only you see it)"), max_length=200, required=False,
        widget=forms.TextInput(attrs={"dir": "auto"}),
    )

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        from .auth import ROLE_LABELS

        super().__init__(*args, **kwargs)
        self.fields["role"].choices = list(ROLE_LABELS.items())


class RoleForm(forms.Form):
    role = forms.ChoiceField(choices=())

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        from .auth import ROLE_LABELS

        super().__init__(*args, **kwargs)
        self.fields["role"].choices = list(ROLE_LABELS.items())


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


class ImageUploadForm(forms.Form):
    """One image for the site's assets (checked by :mod:`wg_studio.media` when stored)."""

    image = forms.FileField(
        label=_("Image"),
        help_text=_("JPEG, PNG, GIF, WebP or AVIF. SVG files are not accepted."),
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/gif,image/webp,image/avif"}),
    )
    alt = forms.CharField(
        label=_("Description (alt text)"),
        required=False,
        max_length=200,
        strip=True,
        help_text=_("What the picture shows, for people who cannot see it."),
    )
    fingerprint = forms.CharField(widget=forms.HiddenInput, required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("auto_id", "upload_%s")  # unique ids next to the page's own form
        super().__init__(*args, **kwargs)
