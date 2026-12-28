"""Named libraries, the Statsforge version of LIBNAME.

>>> from statsforge_sas import lib, libraries
>>> risk = lib("risk")
>>> risk["accounts"].head()
"""

from .database import DataError
from .library import Dataset, Library, lib, libraries

__all__ = ["DataError", "Dataset", "Library", "lib", "libraries"]
