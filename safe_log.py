"""Diagnostics for exceptions that are deliberately swallowed.

QGIS plugins.qgis.org enforces Bandit rule B110 (try/except/pass) as a
mandatory security rule. Routing every ignored exception through this
helper keeps call sites explicit and searchable while keeping a single,
auditable place for the (debug-level) diagnostic output.
"""

import logging

_LOG = logging.getLogger("pro_toolbox")


def log_ignored(context, exc):
    """Record an intentionally ignored exception; never raises."""
    _LOG.debug("Ignored exception in %s: %s", context, exc)
