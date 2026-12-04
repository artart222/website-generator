"""Read templates written for the Django engine with the Jinja engine.

The bundled themes, the commerce templates and many site overrides use the
Django template language. :func:`django_to_jinja` rewrites the part of it
that wg templates use into Jinja, so ``build.template_engine: jinja`` works
with every theme:

* ``{% load ... %}`` is dropped;
* wg tags become function calls: ``{% t "key" n=x %}`` -> ``{{ t("key", n=x) }}``
  (``{% t "key" as name %}`` -> ``{% set name = t("key") %}``),
  ``{% relative_url x %}`` -> ``{{ relative_url(x) }}`` (also ``absolute_url``,
  ``format_date``, ``format_money``, ``format_number``, ``localize_digits``);
* ``x.key`` looks up a mapping key before an attribute and a ``{% for %}``
  over a callable calls it, as Django does (``d.items``);
* filters with an argument: ``x|default:"a"`` -> ``x|default("a", true)``
  (Django's ``default`` also replaces empty values), ``x|stringformat:"02d"``
  -> ``x|stringformat("02d")``, any other ``x|f:arg`` -> ``x|f(arg)``;
* ``forloop.counter``/``counter0``/``revcounter``/``first``/``last`` ->
  ``loop.index``/``index0``/``revindex``/``first``/``last``, ``{% cycle a b %}``
  -> ``{{ loop.cycle(a, b) }}``, ``{% empty %}`` -> ``{% else %}``,
  ``{{ block.super }}`` -> ``{{ super() }}``.

Jinja syntax passes through unchanged, so a template may already be Jinja.
Anything outside this subset (custom Django tags, ``{% url %}``...) is left
as is and fails with Jinja's own error message.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

FUNCTION_TAGS = (
    "t",
    "relative_url",
    "absolute_url",
    "format_date",
    "format_money",
    "format_number",
    "localize_digits",
)

_TAG = re.compile(r"\{%-?\s*(.*?)\s*-?%\}", re.DOTALL)
_VAR = re.compile(r"\{\{-?\s*(.*?)\s*-?\}\}", re.DOTALL)
_STRING = r"\"[^\"]*\"|'[^']*'"
_ARG = rf"(?:{_STRING}|[\w.\-]+)"
_FORLOOP = {
    "forloop.counter0": "loop.index0",
    "forloop.counter": "loop.index",
    "forloop.revcounter0": "loop.revindex0",
    "forloop.revcounter": "loop.revindex",
    "forloop.first": "loop.first",
    "forloop.last": "loop.last",
}
_TOKEN = re.compile(rf"(?:{_STRING}|[^\s\"']+)+")


_EXPRESSION_PART = re.compile(
    rf"(?P<string>{_STRING})"
    rf"|\|\s*(?P<filter>\w+)\s*:\s*(?P<arg>{_ARG})"
    r"|\bforloop\.(?P<loop>counter0|counter|revcounter0|revcounter|first|last)\b"
    r"|\bblock\.super\b"
)


def _expression_part(match: re.Match[str]) -> str:
    if match.group("string") is not None:
        return match.group(0)  # string literals are never rewritten
    if match.group("filter") is not None:
        name, arg = match.group("filter"), match.group("arg")
        if name == "default":
            return f"|default({arg}, true)"
        return f"|{name}({arg})"
    if match.group("loop") is not None:
        return _FORLOOP[f"forloop.{match.group('loop')}"]
    return "super()"


def convert_expression(expression: str) -> str:
    """Django variable syntax (filters, ``forloop``) in ``expression`` -> Jinja."""
    return _EXPRESSION_PART.sub(_expression_part, expression)


def _call(name: str, args: list[str]) -> str:
    target = ""
    if len(args) >= 2 and args[-2] == "as" and re.fullmatch(r"\w+", args[-1]):
        target, args = args[-1], args[:-2]
    positional = []
    keywords = []
    for arg in args:
        key, sep, value = arg.partition("=")
        if sep and re.fullmatch(r"\w+", key) and not arg.startswith(("'", '"')):
            keywords.append(f"{key}={convert_expression(value)}")
        else:
            positional.append(convert_expression(arg))
    call = f"{name}({', '.join([*positional, *keywords])})"
    if target:
        return "{% set " + target + " = " + call + " %}"
    return "{{ " + call + " }}"


def _tag(match: re.Match[str]) -> str:
    body = match.group(1)
    tokens = _TOKEN.findall(body)
    if not tokens:
        return match.group(0)
    name, args = tokens[0], tokens[1:]
    if name == "load":
        return ""
    if name in FUNCTION_TAGS:
        return _call(name, args)
    if name == "cycle":
        return (
            "{{ loop.cycle("
            + ", ".join(convert_expression(arg) for arg in args)
            + ") }}"
        )
    if name == "empty":
        return "{% else %}"
    if name == "for":
        # Django calls a callable it loops over (``{% for k, v in d.items %}``).
        names, sep, iterable = body[len(name) :].strip().partition(" in ")
        if sep:
            reversed_ = iterable.strip().endswith(" reversed")
            iterable = iterable.strip().removesuffix(" reversed").strip()
            loop = f"django_call({convert_expression(iterable)})"
            if reversed_:
                loop += "|reverse"
            return "{% for " + names.strip() + " in " + loop + " %}"
    if name in {"if", "elif", "for", "with", "include", "extends", "set"}:
        return (
            "{% " + name + " " + convert_expression(body[len(name) :].strip()) + " %}"
        )
    return match.group(0)


def _variable(match: re.Match[str]) -> str:
    return "{{ " + convert_expression(match.group(1)) + " }}"


def django_to_jinja(source: str) -> str:
    """Rewrite wg's Django template subset in ``source`` into Jinja."""
    if not any(marker in source for marker in ("{%", "|", "forloop", "block.super")):
        return source
    # {% raw %} blocks are left alone.
    pieces = re.split(
        r"(\{%-?\s*raw\s*-?%\}.*?\{%-?\s*endraw\s*-?%\})", source, flags=re.DOTALL
    )
    for index in range(0, len(pieces), 2):
        piece = _TAG.sub(_tag, pieces[index])
        pieces[index] = _VAR.sub(_variable, piece)
    return "".join(pieces)


def django_call(value: Any) -> Any:
    """Call ``value`` when it is callable, as Django does with variables."""
    if callable(value) and not getattr(value, "do_not_call_in_templates", False):
        return value()
    return value


def lookup(obj: Any, attribute: Any, default: Any) -> Any:
    """Django's lookup order for ``obj.attribute``: a mapping key before an attribute."""
    if isinstance(obj, Mapping):
        try:
            return obj[attribute]
        except (KeyError, TypeError):
            pass
    return default


def stringformat(value: Any, spec: str) -> str:
    """Django's ``stringformat`` filter: ``"%" + spec`` applied to ``value``."""
    try:
        return ("%" + str(spec)) % value
    except (TypeError, ValueError):
        return ""
