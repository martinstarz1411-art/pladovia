"""The one place for name, version, identifiers and colours.

Renaming the application means editing this file (and regenerating the icons
with ``build/make_icons.py``). The build scripts read their values from here.
A customised edition can override every upper-case name in ``brand_local.py``.
"""

NAME = "Pladovia"
VERSION = "1.0.0"
PUBLISHER = "MarNova Studios"
COPYRIGHT = "Copyright (C) 2026 Martin Starz (MarNova Studios) and contributors"
DESCRIPTION = "Emulator for GB, GBC, GBA and NDS games"
LICENSE = "GPL-3.0-or-later"
SOURCE_URL = "https://github.com/marnova-studios/pladovia"      # public source location, shown in the About screen
APP_ID = "app.pladovia"              # also the Windows AppUserModelID
INSTALLER_ID = "7976969E-6291-4B43-B5BA-B6977DFAFB3E"
EXE_NAME = "Pladovia"
DATA_FOLDER = "Pladovia"             # %USERPROFILE%\<DATA_FOLDER>
BACKUP_FOLDER = "backups"             # below saves
# Legal notice shown in the About screen; blocks separated by an empty line, first line = heading. "" hides it.
IMPRINT = """Anbieter / Provider
Martin Starz, MarNova Studios
Nördlinger Straße 11, 73469 Utzmemmingen, Deutschland / Germany

Kontakt / Contact
E-Mail: laermprotokoll26@gmail.com

Umsatzsteuer / VAT
Kleinunternehmer nach § 19 Abs. 1 UStG, es wird keine Umsatzsteuer berechnet. / No VAT is charged (small business rule).

Streitschlichtung / Dispute resolution
Wir sind nicht bereit oder verpflichtet, an Streitbeilegungsverfahren vor einer Verbraucherschlichtungsstelle teilzunehmen.
We are neither willing nor obliged to take part in dispute resolution before a consumer arbitration board."""
BASE = None                           # root of additional resources; None = program resources

# Colours (R, G, B)
COLORS = {
    "bg": (13, 15, 22),
    "bg2": (18, 21, 31),
    "panel": (24, 28, 41),
    "panel2": (35, 40, 57),
    "line": (47, 53, 74),
    "text": (236, 239, 247),
    "dim": (150, 158, 182),
    "accent": (94, 226, 196),         # lume green
    "accent_dark": (22, 88, 84),
    "on_accent": (8, 28, 27),
    "violet": (134, 120, 255),
    "red": (244, 98, 104),
    "green": (104, 214, 142),
}
# Tile colours per system
SYSTEM_COLORS = {"gb": (92, 138, 96), "gbc": (156, 92, 178), "gba": (88, 96, 196), "nds": (58, 138, 172)}

try:
    from . import brand_local as _local
except ImportError:
    pass
else:
    globals().update({k: v for k, v in vars(_local).items() if k.isupper()})
