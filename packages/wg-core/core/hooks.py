"""One dispatcher for every build lifecycle event.

Before the plugin and extension systems were unified, build code called
``plugin_manager.run_hook(...)`` and ``extension_manager.run_build_hook(...)``
separately, with different arguments, different event lists and different
error handling (extension hook errors escaped unwrapped). :class:`HookBus`
replaces both call sites:

* plugins run first (in load order), then extension build hooks (in
  registration order);
* every participant gets the same keyword arguments; a hook that does not
  accept ``**kwargs`` only receives the arguments it names;
* errors follow one policy: strict builds raise :class:`~core.errors.PluginError`,
  lenient builds log the error and carry on.
"""

from __future__ import annotations

import inspect
import logging
from collections.abc import Callable
from typing import Any

from wg_contracts.hooks import LifecycleEvent, event_name

from .errors import PluginError

_SIGNATURE_CACHE: dict[Any, frozenset[str] | None] = {}


def _accepted_names(func: Callable[..., Any]) -> frozenset[str] | None:
    """Keyword names ``func`` accepts, or None when it takes ``**kwargs``."""
    key = getattr(func, "__func__", func)
    try:
        return _SIGNATURE_CACHE[key]
    except (KeyError, TypeError):
        pass
    try:
        params = list(inspect.signature(func).parameters.values())
    except (TypeError, ValueError):
        names: frozenset[str] | None = None
    else:
        if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params):
            names = None
        else:
            names = frozenset(
                p.name
                for p in params
                if p.kind
                in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)
            )
    try:
        _SIGNATURE_CACHE[key] = names
    except TypeError:  # unhashable callable
        pass
    return names


def accepted_kwargs(func: Callable[..., Any], kwargs: dict[str, Any]) -> dict[str, Any]:
    """The subset of ``kwargs`` that ``func`` accepts (all of them with ``**kwargs``).

    New events may pass more arguments than an older hook was written for;
    filtering keeps those hooks working.
    """
    names = _accepted_names(func)
    if names is None:
        return kwargs
    return {key: value for key, value in kwargs.items() if key in names}


class HookBus:
    """Dispatch lifecycle events to plugins and extension build hooks."""

    def __init__(self, plugin_manager: Any, extension_manager: Any, *, strict: bool = True) -> None:
        self.plugin_manager = plugin_manager
        self.extension_manager = extension_manager
        self.strict = strict
        self.logger = logging.getLogger(__name__)

    def emit(self, event: str | LifecycleEvent, **kwargs: Any) -> None:
        """Run ``event`` on every participant; return values are ignored."""
        self._dispatch(event, kwargs, collect=False)

    def collect(self, event: str | LifecycleEvent, **kwargs: Any) -> list[Any]:
        """Run ``event`` and return the non-None results (plugins first)."""
        return self._dispatch(event, kwargs, collect=True)

    def _dispatch(self, event: str | LifecycleEvent, kwargs: dict[str, Any], *, collect: bool) -> list[Any]:
        name = event_name(event)
        results: list[Any] = []
        if self.plugin_manager is not None:
            if collect:
                results.extend(self.plugin_manager.run_hook_collect(name, **kwargs))
            else:
                self.plugin_manager.run_hook(name, **kwargs)
        registry = getattr(self.extension_manager, "build_hook_registry", None)
        if registry is None:
            return results
        for func in registry.hooks_for(name):
            try:
                result = func(**accepted_kwargs(func, kwargs))
            except Exception as exc:  # noqa: BLE001 - extension isolation boundary
                self._handle_error(func, name, exc)
                continue
            if result is not None:
                results.append(result)
        return results

    def _handle_error(self, func: Callable[..., Any], event: str, exc: Exception) -> None:
        owner = getattr(func, "__qualname__", repr(func))
        message = f"Extension hook '{owner}' failed on '{event}': {exc}"
        if self.strict:
            raise PluginError(message) from exc
        self.logger.error(message, exc_info=exc)
