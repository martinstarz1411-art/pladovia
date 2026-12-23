"""Hooks for an optional add-on module ``emu.addon``.

The application works without any add-on. If one is present it may define:

``patch(name, namespace)``
    called once at the end of ``config``, ``paths``, ``roms`` and ``hints``
    with the namespace of that module, to change or add module attributes.
``extend(name, cls)``
    returns the class to use instead of ``cls``; called for ``"Game"``,
    ``"Session"`` and ``"App"``. Usually a subclass that overrides the
    ``ext_*`` methods, which are empty in this package.

The add-on module itself must not import ``app``, ``session`` or ``roms`` at
module level, because it is loaded while these are still being imported.
"""
from __future__ import annotations

import importlib.util

ADDON = None
if importlib.util.find_spec(__package__ + ".addon") is not None:
    from . import addon as ADDON


def patch(name: str, namespace: dict):
    fn = getattr(ADDON, "patch", None)
    if fn:
        fn(name, namespace)


def extend(name: str, cls):
    fn = getattr(ADDON, "extend", None)
    return (fn(name, cls) or cls) if fn else cls
