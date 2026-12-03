"""Deprecated location of ``BaseExtension``.

Import it from :mod:`wg_contracts.extension` (or ``wg_contracts``) instead.
"""

import warnings

from wg_contracts.extension import BaseExtension

warnings.warn(
    "extensions.base is deprecated; import BaseExtension from wg_contracts.extension.",
    DeprecationWarning,
    stacklevel=2,
)

__all__ = ["BaseExtension"]
