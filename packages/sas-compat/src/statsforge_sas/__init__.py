"""Named libraries, the Statsforge version of LIBNAME.

>>> from statsforge_sas import lib, libraries
>>> risk = lib("risk")
>>> risk["accounts"].head()
"""

from .library import Dataset, Library, lib, libraries

__all__ = ["Dataset", "Library", "lib", "libraries"]
