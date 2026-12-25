"""Release check: looks for unwanted words and files in the FINISHED release files.

    python build/check_neutral.py [--release FOLDER] [--program FOLDER] [--log FILE] [--verbose]

Examined are the program folder, the modules inside the .exe (names, constants, file names of the byte code), the portable
ZIP, the source ZIP and the installer: its own texts, and with the compiler log of build.py (--log, default
_build/installer.log) that it contains exactly the files of the examined portable ZIP. For a complete check of the
installer, install it and pass the installed folder as --program.
All files are searched as bytes, also in UTF-16 and inside nested ZIP files.
The search words are stored rotated by 13 letters, so that this file does not find itself.
"""
from __future__ import annotations

import argparse
import codecs
import io
import marshal
import os
import re
import sys
import types
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# whole words (letters and digits before/after are not allowed); others match anywhere
ANYWHERE = """cbxrzba cbxézba ahmybpxr cvxnpuh nmnune pvgen lhmh fhqnpuv elhwvak obkneg enaqbzvmre enaqbzvfre
enaqb-mk puneznaqre puneznaqre puneznaqre ohyonfnhe fdhvegyr puvxbevgn plaqndhvy gbgbqvyr gerrpxb gbepuvp
zhqxvc ghegjvt puvzpune cvcyhc favil grcvt bfunjbgg fuvtttl fuvttl zrjgjb enldhnmn tebhqba xlbter qvnytn cnyxvn tvengvan erfuvenz
mrxebz krearnf liryvgny neprhf qrbklf wvenpuv prprov qnexenv funlzva yhtvn enldhnmn pbybepbcl pbybevpbaf rirag_haybpx
fgnem znegva cebwrxgr\\fcvryr cebwrxgr/fcvryr puncyva cbxrqrk cbxéqrk cbxéonyy cbxronyy fcvryfgnaq-ghnfpu
svefgobbg.ova ovbf7.ova ovbf9.ova svezjner.ova nrf_xrlf gvgyrxrl frrqqo obbg9 qrfzhzr""".split()
WORDS = """hce hcek 3qf pvn app nezvcf tnzrfunex pbqroernxre fhcre\\sznevb znevb mryqn zrgebvq xveol avagraqb
nccyrgfznegva fgnem tnzr\\sobl qf\\syvgr avagraqb\\sqf avagraqb\\s3qf tnzrphor cbpxrg\\szbafgref? havirefny\\scbx.zba grnz\\sebpxrg""".split()
GAME_FILES = "to top ton aqf pvn ppv 3qf fni fez fgngr egp wne pynff".split()
SYSTEM_FILES = "ovbf svezjner obbg9 nrf_xrlf".split()


# (path pattern, matched text pattern, reason) - every exception is explained
ALLOWED = [
    (r"(emu/brand(\.py)?|pyz:emu\.brand|docs/Pladovia-(Anleitung|Manual)\.html|(^|/)Pladovia-(Anleitung|Manual)\.html|\.exe|build/build\.py)($|:|!)", r"^(fgnem|znegva)$",
     "legal notice, copyright and source address of the provider"),
    (r"cores/melondsds_libretro\.dll$", r"^ovbf[79]\.ova$", "file names of optional system files; the application always uses the built-in free replacement"),
    (r"cores/mgba_libretro\.dll$", r"^lhmh$", "part of a number table, not a word"),
    (r"controllers/gamecontrollerdb\.txt$", r"^(avagraqb|tnzrphor)$", "device names reported by controllers (technical identification)"),
    (r"licenses/(components\.json|.*\.txt)$|THIRD_PARTY_LICENSES\.txt$", r"^(znegva|avagraqb|app)$",
     "names of authors inside third-party licence texts"),
    (r"emu/app(\.py)?($|:)", r"^avagraqb$", "recognises controllers whose confirm button is on the right by the device name"),
    (r"pyz:emu\.app$", r"^avagraqb$", "see above"),
    (r"(numpy|pygame|Lib|base_library\.zip|pyz:)", r"^(znegva|app|pvn|hce|fgnem)$",
     "author names and identifiers in unmodified third-party modules"),
    (r"(python312|libscipy_openblas[^/]*|SDL2[^/]*|libffi-8)\.dll$|\.pyd$", r"",
     "unmodified third-party binary (controller names, short random byte sequences)"),
    (r"(cores/README\.md|build/CORES\.md|SOURCES\.txt)$", r"^znegva$", "account name in the address of a source repository"),
]


def rot(s):
    return codecs.decode(s, "rot13")


def pattern():
    any_ = "|".join(sorted({re.escape(rot(w)) for w in ANYWHERE}, key=len, reverse=True))
    words = "|".join(rot(w.replace("\\s", "\x01")).replace("\x01", "[ _-]?") for w in WORDS)
    return re.compile(rf"(?i:{any_})|(?i:(?<![a-z0-9])(?:{words})(?![a-z0-9]))")


RX = pattern()
MICROSOFT = re.compile(r"(^|/)(vcruntime|msvcp|concrt|ucrtbase|api-ms-win)[^/]*\.dll$", re.I)
BAD_FILES = re.compile(rf"\.({'|'.join(map(rot, GAME_FILES))})$|(^|/)({'|'.join(map(rot, SYSTEM_FILES))})[^/]*\.(bin|rom|txt)$"
                       r"|(^|/)(config\.json|UserData|_venv|__pycache__|devtest\.exe)", re.I)
hits, allowed, files = [], {}, 0


def report(path, text, what="text"):
    word = text.lower()
    for i, (p, w, _why) in enumerate(ALLOWED):
        if re.search(p, path) and re.search(rot(w) if w else "", word):
            allowed.setdefault(i, {}).setdefault(path, set()).add(text)
            return
    hits.append(f"{path}: {what} {text!r}")


def scan_text(path, s):
    for m in {m[0] for m in RX.finditer(s)}:
        report(path, m)


def program_part(data):
    """The .exe itself without the compressed archive appended to it (that one is unpacked and examined separately)."""
    import struct
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    sections, optional = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    end = 0
    for i in range(sections):
        size, start = struct.unpack_from("<II", data, pe + 24 + optional + 40 * i + 16)
        end = max(end, size + start)
    return data[:end]


def scan_bytes(path, data):
    global files
    files += 1
    if data[:2] == b"MZ" and path.lower().endswith(".exe"):
        data = program_part(data)
    if BAD_FILES.search(path) or MICROSOFT.search(path):
        hits.append(f"{path}: file type")
    if data[:4] == b"PK\3\4":
        scan_zip(path, data)
        return
    if data[:8] == b"\x89PNG\r\n\x1a\n":                    # only the texts of a picture, not its compressed pixels
        data = re.sub(rb"IDAT.*(?=....IEND)", b"", data, flags=re.S)
    text = None
    if b"\0" not in data[:4096]:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            pass
    if text is not None:
        scan_text(path, text)
        return
    for m in re.finditer(rb"[\x20-\x7e\xa0-\xff]{6,}", data):  # readable texts, not random bytes
        scan_text(path, m[0].decode("latin-1"))
    for off in (0, 1):                                     # UTF-16 texts of Windows programs
        wide = data[off:]
        for m in re.finditer(rb"(?:[\x20-\x7e\xa0-\xff]\0){6,}", wide):
            scan_text(path, m[0].decode("utf-16-le"))


def scan_zip(path, data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            scan_text(f"{path}!{n}", n)
            if not n.endswith("/"):
                scan_bytes(f"{path}!{n}", z.read(n))


def strings_of(code):
    yield from (code.co_filename, code.co_name, *code.co_names, *code.co_varnames)
    todo = list(code.co_consts)
    while todo:
        c = todo.pop()
        if isinstance(c, str):
            yield c
        elif isinstance(c, bytes):
            yield c.decode("latin-1")
        elif isinstance(c, (tuple, frozenset)):
            todo += c
        elif isinstance(c, types.CodeType):
            yield from strings_of(c)


def scan_exe(path):
    """Modules inside the archive of the program."""
    from PyInstaller.archive.readers import ArchiveReadError, CArchiveReader
    try:
        arc = CArchiveReader(path)
    except ArchiveReadError:                               # start program of the portable edition: no Python inside
        with open(path, "rb") as fh:
            if b"BSJB" not in fh.read():            # only a .NET program may be without an archive
                raise
        print(f"  {os.path.basename(path)}: start program")
        return 0
    n = 0
    for name, entry in arc.toc.items():
        if entry[-1] in ("z", "Z") or name.lower().endswith(".pyz"):
            pyz = arc.open_embedded_archive(name)
            for mod in pyz.toc:
                n += 1
                scan_text(f"pyz:{mod}", mod)
                code = pyz.extract(mod)
                if isinstance(code, types.CodeType):
                    for s in strings_of(code):
                        scan_text(f"pyz:{mod}", s)
        else:
            data = arc.extract(name)
            scan_text(f"exe:{name}", name)
            if entry[-1] in ("s", "m", "M"):
                for s in strings_of(marshal.loads(data)):
                    scan_text(f"exe:{name}", s)
            elif data:
                scan_bytes(f"exe:{name}", data)
    print(f"  {os.path.basename(path)}: {n} modules")
    return n


def scan_folder(folder):
    for dp, _dn, names in os.walk(folder):
        for f in names:
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, folder).replace(os.sep, "/")
            scan_text(rel, rel)
            with open(p, "rb") as fh:
                scan_bytes(rel, fh.read())
            if f.lower().endswith(".exe") and "/" not in rel:
                scan_exe(p)


def installer_files(path):
    """Files that the compiler has put into the installer, relative to the program folder."""
    if not os.path.isfile(path):
        return set()
    with open(path, encoding="utf-8") as fh:
        names = re.findall(r"^\s*Compressing: (.+?)(?:   \(.*\))?$", fh.read(), re.M)
    out = set()
    for n in names:
        parts = re.split(r"[\\/]dist[\\/][^\\/]+[\\/]", n)
        if len(parts) == 2:
            out.add(parts[1].replace("\\", "/").lower())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=os.path.join(ROOT, "_release"))
    ap.add_argument("--program", default=None, help="program folder, e.g. an installed copy")
    ap.add_argument("--log", default=os.path.join(ROOT, "_build", "installer.log"), help="compiler log of the installer")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if a.program:
        print(a.program)
        scan_folder(a.program)
    packed = set()                                         # files of the portable ZIP
    found = [os.path.join(a.release, f) for f in sorted(os.listdir(a.release))] if os.path.isdir(a.release) else []
    for p in found:
        if os.path.isdir(p):
            continue
        print(p)
        name = os.path.basename(p)
        with open(p, "rb") as fh:
            data = fh.read()
        scan_text(name, name)
        if p.endswith(".zip"):
            scan_zip(name.split("-")[-1], data)
            with zipfile.ZipFile(p) as z:                  # the program inside the portable archive
                import tempfile
                if "Portable" in name:
                    packed = {i.filename.split("/", 1)[1].lower() for i in z.infolist() if not i.is_dir()} - {"portable.txt"}
                    packed -= {f for f in packed if f.endswith("app.exe") and f[:-7] + ".exe" in packed}   # see build.py
                for n in z.namelist():
                    if n.count("/") == 1 and n.endswith(".exe"):
                        with tempfile.TemporaryDirectory() as tmp:
                            scan_exe(z.extract(n, tmp))
        else:
            scan_bytes(name, data)
            listed = installer_files(a.log)
            for f in sorted(listed ^ packed):
                hits.append(f"{name}: {f} is only in the {'installer' if f in listed else 'portable ZIP'}")
            print(f"  {len(listed)} files, the same as in the portable ZIP" if listed == packed else "  different files")
    if a.verbose:
        for i, by in allowed.items():
            print(f"\nallowed: {ALLOWED[i][2]}")
            for path, words in sorted(by.items()):
                print(f"   {path}: {', '.join(sorted(words))[:200]}")
    print(f"\n{files} files examined, {sum(len(v) for v in allowed.values())} explained exceptions, {len(hits)} findings")
    for h in sorted(set(hits)):
        print("  FOUND", h)
    if not files:
        print("  FOUND nothing to examine")
    sys.exit(1 if hits or not files else 0)


if __name__ == "__main__":
    main()
