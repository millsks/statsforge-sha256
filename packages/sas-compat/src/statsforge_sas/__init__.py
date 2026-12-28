"""Named libraries, the Statsforge version of LIBNAME.

>>> from statsforge_sas import lib, libraries
>>> risk = lib("risk")
>>> risk["accounts"].head()
"""

from .compare import Comparison, compare
from .database import DataError
from .library import Dataset, Library, lib, libraries
from .projects import new_project
from .sources import ProjectError, package_sources, remove_token, save_token

__all__ = [
    "Comparison",
    "DataError",
    "Dataset",
    "Library",
    "ProjectError",
    "compare",
    "lib",
    "libraries",
    "new_project",
    "package_sources",
    "remove_token",
    "save_token",
]
