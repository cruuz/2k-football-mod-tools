"""One thread for NumPy's matrix library, set before anything loads NumPy. Processes the Studio starts inherit it.

``mod_editor/__init__.py`` imports this first. Hotfix 81.2: NumPy 2.3.5 (Python 3.13 and 3.14) carries OpenBLAS 0.3.30. After
this process has forked, as Linux does for a pool of helpers, that library's next call with more than one thread takes its own
lock twice (exec_blas_async, then blas_thread_init) and waits for itself forever: a build stood still at "Installing team logos
and scorebug effects" without a message. With one thread it never takes that lock. The results have the same bytes.

The value is set, not offered: a larger number from the computer's own settings would bring the standstill back.
"""
import os as _os

_os.environ["OPENBLAS_NUM_THREADS"] = "1"
