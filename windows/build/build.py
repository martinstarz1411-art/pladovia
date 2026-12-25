"""Builds the release files.

    python build/build.py [--out FOLDER] [--addon FOLDER] [--keep-devtest] [--only-program] [--package]

1. PyInstaller creates the program folder (one folder, every library a separate file).
2. Licence texts are reduced to the components that are really contained.
3. Portable ZIP (with portable.txt: user data stays next to the program). NAME.exe in it is a small start program
   (launcher.cs) that explains a missing Microsoft runtime; the application itself is called NAMEApp.exe there.
4. Installer with Inno Setup 6.
5. ZIP with the complete source code of this application.

All work happens in _build/, which can be deleted afterwards. --addon builds a customised edition with the modules of
FOLDER/emu and the resource folders in FOLDER; no source ZIP is made for it.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "_build")
SOURCE_ITEMS = ["pladovia.py", "emu", "assets", "build", "controllers", "docs", "licenses", "tests", "LICENSE.txt",
                "README.md", "ENTWICKLUNG.md"]
# modules and libraries that the application does not use
EXCLUDES = ["tkinter", "_tkinter", "unittest", "pydoc", "doctest", "test", "setuptools", "pip", "pkg_resources", "xmlrpc",
            "http", "ftplib", "smtplib", "email", "sqlite3", "asyncio", "multiprocessing", "concurrent", "ssl", "_ssl",
            "_hashlib", "bz2", "_bz2", "lzma", "_lzma", "pygame.mixer", "pygame.mixer_music", "pygame._sdl2.mixer",
            "pygame.midi", "pygame.pypm", "pygame.sndarray", "pygame._freetype", "pygame.freetype", "pygame.ftfont",
            "pygame.camera", "pygame._camera", "pygame._camera_opencv", "pygame.gfxdraw", "pygame.examples",
            "pygame.tests", "pygame.docs", "numpy.f2py", "numpy.testing", "numpy.distutils"]
DROP = ["freesansbold.ttf", "pygame_icon.icns", "sdl2_mixer.dll", "libogg-0.dll", "libopus-0.dll",
        "libopusfile-0.dll", "libwavpack-1.dll", "libxmp.dll", "libtiff-5.dll", "portmidi.dll", "freetype.dll",
        "libcrypto-3.dll", "libssl-3.dll"]
RUNTIME_URL = "https://aka.ms/vs/17/release/vc_redist.x64.exe"
RUNTIME_MIN = "14.42.34438.0"        # version the Python and numpy binaries were delivered with
RUNTIME_NOTE = "Runtime - Laufzeit.txt"
ADDON_SOURCES = ("emu", "docs", "tests", "build", "licenses", "__pycache__")      # every other folder is a resource


def log(msg):
    print(f"{time.strftime('%H:%M:%S')} {msg}", flush=True)


def ignore(_dir, names):
    return {n for n in names if n in ("__pycache__", ".git", "_venv", "_build") or n.endswith((".pyc", ".tmp"))}


def copy(src, dst):
    if os.path.isdir(src):
        shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)
    else:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)


def controller_database(path):
    """Keep only the entries for Windows; brand names of games are removed from the names."""
    with open(path, encoding="utf-8") as fh:
        lines = [x for x in fh.read().splitlines() if "platform:Windows" in x]
    head = ["# SDL_GameControllerDB, https://github.com/mdqinc/SDL_GameControllerDB (zlib licence, see LICENSE)",
            "# Altered version: entries for Windows only, some device names shortened."]
    lines = [re.sub(r",Hori Pok\w+ Tournament ", ",Hori ", x) for x in lines]
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(head + lines) + "\n")


def staging(addon):
    """Clean copy of the source tree: nothing else can get into the program."""
    src = os.path.join(WORK, "src")
    for item in SOURCE_ITEMS + ["cores"]:
        p = os.path.join(ROOT, item)
        if os.path.exists(p):
            copy(p, os.path.join(src, item))
    controller_database(os.path.join(src, "controllers", "gamecontrollerdb.txt"))
    if addon:
        for item in os.listdir(os.path.join(addon, "licenses")):
            if item != "components.json":
                copy(os.path.join(addon, "licenses", item), os.path.join(src, "licenses", item))
        comps = read_json(src, "licenses", "components.json") + read_json(addon, "licenses", "components.json")
        write_json(comps, src, "licenses", "components.json")
        if os.path.isdir(os.path.join(addon, "docs")):
            shutil.rmtree(os.path.join(src, "docs"), ignore_errors=True)
            copy(os.path.join(addon, "docs"), os.path.join(src, "docs"))
    return src


def read_json(*p):
    with open(os.path.join(*p), encoding="utf-8") as fh:
        return json.load(fh)


def write_json(data, *p):
    with open(os.path.join(*p), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)


def brand_values(addon):
    """Name, version and identifiers, read in a separate process (with the add-on, if there is one)."""
    code = ("import json,sys;sys.path.insert(0,sys.argv[1]);from emu import brand;"
            "print(json.dumps({k:v for k,v in vars(brand).items() if k.isupper() and isinstance(v,str)}))")
    env = {**os.environ, "EMU_ADDON_DIR": addon or "", "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
    return json.loads(subprocess.run([sys.executable, "-c", code, ROOT], env=env, check=True, capture_output=True,
                                     encoding="utf-8").stdout)


def imports_of(folder):
    """Modules used by add-on files: they are loaded at run time, so PyInstaller cannot see them."""
    out = set()
    for dp, dn, files in os.walk(folder):
        dn[:] = [d for d in dn if d != "__pycache__"]
        for f in files:
            if not f.endswith(".py"):
                continue
            with open(os.path.join(dp, f), encoding="utf-8-sig") as fh:
                for n in ast.walk(ast.parse(fh.read())):
                    if isinstance(n, ast.Import):
                        out |= {a.name for a in n.names}
                    elif isinstance(n, ast.ImportFrom) and not n.level and n.module != "__future__":
                        out |= {n.module, *(f"{n.module}.{a.name}" for a in n.names if n.module in ("ctypes", "pygame"))}
    return sorted(m for m in out if m.split(".")[0] != "emu")


def program(src, b, addon):
    datas, hidden, excludes, drop = [], [], list(EXCLUDES), list(DROP)
    if addon:
        hidden = imports_of(os.path.join(addon, "emu"))
        stage = os.path.join(WORK, "addon")
        copy(os.path.join(addon, "emu"), os.path.join(stage, "emu"))
        datas.append((stage, "addon"))
        needed = ("ssl", "_ssl", "_hashlib", "bz2", "_bz2", "lzma", "_lzma", "email", "http")
        excludes = [m for m in excludes if m not in needed]
        drop = [d for d in drop if not d.startswith(("libcrypto", "libssl"))]
    cfg = dict(src=src, version=b["VERSION"], publisher=b["PUBLISHER"], name=b["NAME"], exe=b["EXE_NAME"],
               copyright=b["COPYRIGHT"], license=b["LICENSE"], datas=datas, hidden=hidden, excludes=excludes, drop=drop)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--distpath", os.path.join(WORK, "dist"), "--workpath", os.path.join(WORK, "work"),
                    os.path.join(src, "build", "app.spec")], check=True, cwd=WORK,
                   env={**os.environ, "APP_BUILD": json.dumps(cfg), "EMU_ADDON_DIR": "",
                        "PYINSTALLER_CONFIG_DIR": os.path.join(WORK, "cache")})
    out = os.path.join(WORK, "dist", b["EXE_NAME"])
    if addon:                                            # large resources: copied directly, unchanged
        for d in sorted(os.listdir(addon)):
            if d not in ADDON_SOURCES and os.path.isdir(os.path.join(addon, d)):
                copy(os.path.join(addon, d), os.path.join(out, "_internal", "addon", d))
    return out


def system_runtime(out):
    """The Microsoft runtime is not distributed with this GPL program: the copy installed in Windows is used.

    numpy imports a renamed private copy of msvcp140.dll; the import is changed to the name of the system file.
    """
    old, new = None, b"msvcp140.dll"
    for dp, _dn, files in os.walk(out):
        for f in files:
            if re.fullmatch(r"(vcruntime|msvcp|concrt)\d.*\.dll", f, re.I):
                if "-" in f:
                    old = f.encode()
                os.remove(os.path.join(dp, f))
    n = 0
    for dp, _dn, files in os.walk(os.path.join(out, "_internal", "numpy")) if old else []:
        for f in files:
            p = os.path.join(dp, f)
            if f.endswith(".pyd"):
                with open(p, "rb") as fh:
                    data = fh.read()
                if old + b"\0" in data:
                    with open(p, "wb") as fh:
                        fh.write(data.replace(old + b"\0", new.ljust(len(old) + 1, b"\0")))
                    n += 1
    if old and not n:
        raise SystemExit("numpy: import of the runtime not found")
    with open(os.path.join(out, RUNTIME_NOTE), "w", encoding="utf-8-sig", newline="\r\n") as fh:
        fh.write("The program does not start? It needs the free Microsoft Visual C++ Redistributable (x64), version "
                 f"{RUNTIME_MIN[:5]} or later.\nMost PCs already have it. Official download from Microsoft:\n{RUNTIME_URL}\n\n"
                 "Das Programm startet nicht? Es braucht das kostenlose Microsoft Visual C++ Redistributable (x64), Version "
                 f"{RUNTIME_MIN[:5]} oder neuer.\nAuf den meisten PCs ist es schon da. Offizieller Download bei Microsoft:\n{RUNTIME_URL}\n")
    log(f"Microsoft runtime removed, {n} numpy modules use the system file")


def launcher(src, b):
    """Start program of the portable edition, made with the C# compiler of the .NET Framework in Windows."""
    folder = os.path.join(WORK, "launcher")
    os.makedirs(folder, exist_ok=True)
    csc = os.path.join(os.environ["SystemRoot"], "Microsoft.NET", "Framework64", "v4.0.30319", "csc.exe")
    q = lambda s: '@"' + s.replace('"', '""') + '"'
    info = dict(Title=b["NAME"], Product=b["NAME"], Company=b["PUBLISHER"], Copyright=f"{b['COPYRIGHT']}, {b['LICENSE']}",
                FileVersion=b["VERSION"] + ".0", InformationalVersion=b["VERSION"])
    with open(os.path.join(folder, "values.cs"), "w", encoding="utf-8-sig", newline="\n") as fh:
        fh.write("using System.Reflection;\n" + "".join(f"[assembly: Assembly{k}({q(v)})]\n" for k, v in info.items())
                 + "static class Values\n{\n" + "".join(f"    public const string {k} = {q(v)};\n" for k, v in dict(
                     Name=b["NAME"], Program=b["EXE_NAME"] + "App.exe", Minimum=RUNTIME_MIN, Url=RUNTIME_URL).items()) + "}\n")
    with open(os.path.join(folder, "app.manifest"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("""<?xml version="1.0" encoding="utf-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
    <requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
  <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
    <dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware></windowsSettings></application>
  <dependency><dependentAssembly><assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0"
    processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/></dependentAssembly></dependency>
</assembly>
""")
    exe = os.path.join(folder, b["EXE_NAME"] + ".exe")
    r = subprocess.run([csc, "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001", "/out:" + exe,
                        "/win32icon:" + os.path.join(src, "assets", "icon.ico"), "/win32manifest:app.manifest",
                        os.path.join(src, "build", "launcher.cs"), "values.cs"], cwd=folder, capture_output=True, text=True,
                       encoding="mbcs", errors="replace")
    if r.returncode:
        raise SystemExit("start program: " + r.stdout + r.stderr)
    log("start program for the portable edition")


def licences(src, out, b):
    """Only the components that are part of the program, and one readable file with all texts."""
    names = {f.lower() for _dp, _dn, files in os.walk(out) for f in files}
    names |= {os.path.relpath(os.path.join(dp, f), os.path.join(out, "_internal")).replace(os.sep, "/").lower()
              for dp, _dn, files in os.walk(out) for f in files}
    comps, texts = [], []
    for c in read_json(src, "licenses", "components.json"):
        if "Inno" in c["name"] or any(fnmatch.filter(names, p.replace("...", "").lower()) for p in c["files"]):
            comps.append(c)
    folder = os.path.join(out, "_internal", "licenses")
    used = {c["file"] for c in comps} | {"GPL-3.0.txt", "LGPL-2.1.txt"}
    for f in os.listdir(folder):
        if f not in used and f != "components.json":
            os.remove(os.path.join(folder, f))
    write_json(comps, folder, "components.json")
    texts.append(f"{b['NAME']} {b['VERSION']} contains the components listed here. {b['NAME']} itself is licensed under "
                 f"{b['LICENSE']} (LICENSE.txt).\n")
    for c in comps:
        texts.append(f"* {c['name']} {c['version']}\n  Licence: {c['license']}\n  {c['copyright']}\n  {c['url']}\n"
                     f"  Text: _internal/licenses/{c['file']}")
    for f in sorted({c["file"] for c in comps}):
        with open(os.path.join(folder, f), encoding="utf-8", errors="replace") as fh:
            texts.append("\n" + "=" * 100 + f"\n{f}\n" + "=" * 100 + "\n\n" + fh.read().strip())
    with open(os.path.join(out, "THIRD_PARTY_LICENSES.txt"), "w", encoding="utf-8", newline="\r\n") as fh:
        fh.write("\n".join(texts) + "\n")
    log(f"{len(comps)} third-party components")


def documents(src, out):
    copy(os.path.join(src, "LICENSE.txt"), os.path.join(out, "LICENSE.txt"))
    docs = os.path.join(src, "docs")
    for f in os.listdir(docs) if os.path.isdir(docs) else []:
        copy(os.path.join(docs, f), os.path.join(out, f))


def make_zip(folder, path, top, extra=None, rename=None, add=None):
    """extra: texts, rename: other names for files of the folder, add: further files (name: path)."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, text in (extra or {}).items():
            z.writestr(f"{top}/{name}", text)
        for name, p in (add or {}).items():
            z.write(p, f"{top}/{name}")
        for dp, dn, files in os.walk(folder):
            dn.sort()
            for f in sorted(files):
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, folder)
                z.write(p, f"{top}/{(rename or {}).get(rel, rel)}".replace("\\", "/"))
            if not files and not dn:                     # empty folders matter for some tools
                z.writestr(f"{top}/{os.path.relpath(dp, folder)}/".replace("\\", "/"), "")
    log(f"{path} ({os.path.getsize(path) / 1e6:.0f} MB)")


def installer(out, dest, b, src, name, runtime):
    iscc = next((p for p in (shutil.which("ISCC") or "", os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs",
                "Inno Setup 6", "ISCC.exe"), r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe") if os.path.isfile(p)), None)
    if not iscc:
        raise SystemExit("Inno Setup 6 (ISCC.exe) not found")
    manuals = sorted(f for f in os.listdir(out) if f.endswith(".html"))
    de = next((f for f in manuals if "Anleitung" in f), manuals[0] if manuals else "LICENSE.txt")
    en = next((f for f in manuals if "Manual" in f), de)
    values = dict(AppGuid=b["INSTALLER_ID"], AppName=b["NAME"], AppVersion=b["VERSION"], Publisher=b["PUBLISHER"],
                  Copyright=b["COPYRIGHT"], ExeName=b["EXE_NAME"], SrcDir=out, OutDir=dest, OutName=name,
                  Icon=os.path.join(src, "assets", "icon.ico"), ManualEn=en, ManualDe=de)
    if runtime:
        values.update(RuntimeMin=runtime, RuntimeUrl=RUNTIME_URL)
    r = subprocess.run([iscc, *(f"/D{k}={v}" for k, v in values.items()), os.path.join(src, "build", "installer.iss")],
                       capture_output=True, text=True, encoding="mbcs", errors="replace")
    if r.returncode:
        raise SystemExit(r.stdout[-2000:] + r.stderr)
    with open(os.path.join(WORK, "installer.log"), "w", encoding="utf-8") as fh:      # read by check_neutral.py
        fh.write(r.stdout)
    log(f"{name}.exe ({os.path.getsize(os.path.join(dest, name + '.exe')) / 1e6:.0f} MB)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "_release"))
    ap.add_argument("--addon")
    ap.add_argument("--keep-devtest", action="store_true")
    ap.add_argument("--only-program", action="store_true", help="stop after the program folder in _build/dist")
    ap.add_argument("--package", action="store_true", help="use the program folder of the last build")
    ap.add_argument("--runtime-min", default=RUNTIME_MIN, help="for testing the message of the installer")
    a = ap.parse_args()
    a.out = os.path.abspath(a.out)
    global WORK
    addon = os.path.abspath(a.addon) if a.addon else None
    if addon:
        WORK = os.path.join(ROOT, "_build_addon")
    b = brand_values(addon)
    if a.package:
        src, out = os.path.join(WORK, "src"), os.path.join(WORK, "dist", b["EXE_NAME"])
    else:
        shutil.rmtree(WORK, ignore_errors=True)
        os.makedirs(WORK)
        src = staging(addon)
        log(f"{b['NAME']} {b['VERSION']}: PyInstaller")
        out = program(src, b, addon)
        if not addon:
            system_runtime(out)
            launcher(src, b)
        licences(src, out, b)
        documents(src, out)
    if a.only_program:
        return
    if not a.keep_devtest and os.path.isfile(os.path.join(out, "devtest.exe")):
        os.remove(os.path.join(out, "devtest.exe"))
    for dp, dn, _files in os.walk(out):                  # caches written by test runs
        for d in [d for d in dn if d == "__pycache__"]:
            shutil.rmtree(os.path.join(dp, d))
            dn.remove(d)
    os.makedirs(a.out, exist_ok=True)
    stem = f"{b['NAME'].replace(' ', '-')}-{b['VERSION']}"
    exe = b["EXE_NAME"] + ".exe"
    start = {} if addon else dict(rename={exe: b["EXE_NAME"] + "App.exe"}, add={exe: os.path.join(WORK, "launcher", exe)})
    make_zip(out, os.path.join(a.out, stem + "-Portable.zip"), b["NAME"],
             {"portable.txt": "User data is stored in the folder UserData next to the program.\r\n"
                              "Benutzerdaten liegen im Ordner UserData neben dem Programm.\r\n"}, **start)
    if not addon:
        code = os.path.join(WORK, "code")
        for item in SOURCE_ITEMS:
            if os.path.exists(os.path.join(src, item)):
                copy(os.path.join(src, item), os.path.join(code, item))
        os.makedirs(os.path.join(code, "cores"), exist_ok=True)
        copy(os.path.join(src, "build", "CORES.md"), os.path.join(code, "cores", "README.md"))
        make_zip(code, os.path.join(a.out, stem + "-Source.zip"), stem + "-Source")
    installer(out, a.out, b, src, stem + "-Setup", None if addon else a.runtime_min)


if __name__ == "__main__":
    main()
