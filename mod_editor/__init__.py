"""Public-safe mod project editor for user-owned 2K football game sources."""

__version__ = "1.0.0rc117"

from . import math_threads as _math_threads     # first: before anything loads NumPy
from .core.controller import ModEditorController

__all__ = ["ModEditorController", "__version__"]
