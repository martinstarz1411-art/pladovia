# Emulation cores

Put `mgba_libretro.dll` and `melondsds_libretro.dll` into this folder (take them from the program folder `_internal/cores`
or build them from the sources below).

```
SOURCE CODE OF THE EMULATION CORES
==================================

All cores are own builds from the archives in this folder with the *.patch files listed below (apply with
"git apply" or "patch -p1"). The archives contain the source code at the exact commits. They were downloaded from GitHub; the ZIP comment of
each archive contains the full commit hash. License texts are in the application's
"licenses" folder and inside the archives.

1. mGBA (libretro port)
-----------------------
Shipped file:    mgba_libretro.dll
SHA-256:         fdd833370a58b83dd9b8e9e42eb655fd280c117c189c6f3130e907e29053b490
Changes:         mGBA-pladovia.patch: start-up picture is read from the inserted cartridge instead of a stored copy;
                 device, title and company names removed from texts; option values of mgba_gb_model are DMG, SGB, CGB, SCGB, AGB
Build:           cmake with -DBUILD_LIBRETRO=ON -DSKIP_LIBRARY=ON -DBUILD_QT=OFF -DBUILD_SDL=OFF -DENABLE_DEBUGGERS=OFF -DENABLE_SCRIPTING=OFF
                     -DBUILD_GL=OFF -DBUILD_GLES2=OFF -DBUILD_GLES3=OFF and -DUSE_<x>=OFF for FFMPEG, ZLIB, MINIZIP, PNG, LIBZIP,
                     SQLITE3, ELF, LUA, JSON_C, FREETYPE, LZMA, DISCORD_RPC, EPOXY, EDITLINE; -DCMAKE_C_FLAGS=-DHAVE_NO_LANGEXTRA
                 (compilers as in section 2)
Repository:      https://github.com/libretro/mgba
Commit:          0756cfb071bf1031b60777cfa02efa360a015c32
License:         MPL-2.0; includes inih (BSD-3-Clause)
Source archive:  mgba-libretro-0756cfb071bf1031b60777cfa02efa360a015c32.zip
Archive SHA-256: 51f298b874756b08d9b1f342b197b87c581ec7d5641aecfaf23f4e7aae4a7063

All third-party code that is linked in is contained in the same archive.

2. melonDS DS
-------------
Shipped file:    melondsds_libretro.dll
SHA-256:         8f4640067b6045551b3cb02a0ee75c244c95d7073673aeac3ae5a3618b2cd59b
Version string:  1.4.0
Changes:         melonDS-pladovia.patch (SHA-256 189611d988aabf2b3bf6f0bfd252ac6e39e93ebf85656e4956625d5e160b43e5)
                 1. DSi key constants removed (DSi mode is not offered)
                 2. software 3D renderer shares the lines of a picture between threads
                 melonds-ds-pladovia.patch (melonds-ds) and melonDS-names.patch (_deps/melonds-src):
                 names in texts removed, list of online servers and download of title data removed
Build (Windows): Zig 0.14.1 as C/C++ compiler, CMake 3.31.6, Ninja:
                   cmake -S melonds-ds -B b -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=Windows
                     -DCMAKE_SYSTEM_PROCESSOR=AMD64 "-DCMAKE_C_COMPILER=zig;cc" "-DCMAKE_CXX_COMPILER=zig;c++"
                     "-DCMAKE_ASM_COMPILER=zig;cc" -DENABLE_OPENGL=OFF -DENABLE_OGLRENDERER=OFF
                     -DCMAKE_C_FLAGS="-mcpu=x86_64_v2 -fno-sanitize=all" (the same for CXX and ASM)
                   CMAKE_AR, CMAKE_RANLIB, CMAKE_RC_COMPILER: scripts that call "zig ar", "zig ranlib", "zig rc"
                   if CMake does not find EmbedBinaries: add
                     -DCMAKE_MODULE_PATH=<b>/_deps/embed-binaries-src/cmake
                   git -C b/_deps/melonds-src apply melonDS-pladovia.patch
                   remove " -lonecore" from b/build.ninja (these functions are only looked up at run time)
                   cmake --build b, then llvm-strip
Build (Android): see android/BUILD.md
Repository:      https://github.com/JesseTG/melonds-ds
Commit:          f394adbacb5722ee97c1b37c8064da9a25818310
License:         GPL-3.0-or-later
Source archive:  melonds-ds-f394adbacb5722ee97c1b37c8064da9a25818310.zip
Archive SHA-256: 1e5698e12c2568007ad2b98abc48f479247f79259efa53c24e4e030a300aaf7e
Commit basis:    version 1.4.0 is defined by this commit only (release tag v1.4.0);
                 a later nightly of the same branch head is byte-identical except for
                 build time stamps and checksum.

Dependencies fetched by its build system (cmake/FetchDependencies.cmake):

  melonDS
    Repository:     https://github.com/JesseTG/melonDS
    Commit:         16f127dbb587a73371827ce79689c5d237c4b59b  (pinned as: branch jtg/fix-uninitialized-opengl)
    License:        GPL-3.0-or-later
    Source archive: melonDS-16f127dbb587a73371827ce79689c5d237c4b59b.zip
    Archive SHA-256: 77b54ea2bc33ef524e2149364db7dc00124e411a2c279493dd68fa7d7370d4f2

  libretro-common
    Repository:     https://github.com/libretro/libretro-common
    Commit:         fa8a1b572a444fcb552007019f8caf68281108aa  (pinned as: fa8a1b5)
    License:        MIT (notice in each file)
    Source archive: libretro-common-fa8a1b572a444fcb552007019f8caf68281108aa.zip
    Archive SHA-256: 1bb3942d075b9020b5575bf1c6a0c8858e08ba960286df975ac087d163388151

  embed-binaries
    Repository:     https://github.com/andoalon/embed-binaries
    Commit:         078b62beba97e8192c99bfb16d5e17220cfc7598  (pinned as: 078b62b; build tool)
    License:        MIT
    Source archive: embed-binaries-078b62beba97e8192c99bfb16d5e17220cfc7598.zip
    Archive SHA-256: 7d7efc3b34e5b87166011d63b5b96baa8688be93e820106cb236c31bebf9d42c

  glm
    Repository:     https://github.com/g-truc/glm
    Commit:         6f14f4792a0cde5d0cf2c910506724d61cb95834  (pinned as: 6f14f47)
    License:        MIT OR Happy Bunny
    Source archive: glm-6f14f4792a0cde5d0cf2c910506724d61cb95834.zip
    Archive SHA-256: 022f94b99af5797f2daa48cdb988678bc6b4c636e159266430875abaaf51b3c3

  libslirp
    Repository:     https://github.com/JesseTG/libslirp-mirror
    Commit:         e61dbd459c8c06607b3a84694489427e8ec60f17  (pinned as: e61dbd4)
    License:        BSD-3-Clause
    Source archive: libslirp-e61dbd459c8c06607b3a84694489427e8ec60f17.zip
    Archive SHA-256: 82b7432192365d31b37bca9ae806e32bd62445f4ea17ccdc65162d1aad2d1d55

  pntr
    Repository:     https://github.com/robloach/pntr
    Commit:         a47fe167703b0ac3bfad00785b20b0dce6712509  (pinned as: a47fe16)
    License:        Zlib
    Source archive: pntr-a47fe167703b0ac3bfad00785b20b0dce6712509.zip
    Archive SHA-256: 9426c3258113f22d48866e207b011790a857c1ef27f30a48062304bcc43a54a2

  fmt
    Repository:     https://github.com/fmtlib/fmt
    Commit:         1be298e1bd68957e4cd352e1f676f00e07dcfb57  (pinned as: tag 12.2.0)
    License:        MIT with exception
    Source archive: fmt-1be298e1bd68957e4cd352e1f676f00e07dcfb57.zip
    Archive SHA-256: 8bc0dfbeccc1ba96dc9c0f9bf0bbc95f3c7a35308122618638c5755f389e5e72

  yamc
    Repository:     https://github.com/yohhoy/yamc
    Commit:         4e015a7e8eb0d61c34e6928676c8c78881a72d73  (pinned as: 4e015a7)
    License:        MIT
    Source archive: yamc-4e015a7e8eb0d61c34e6928676c8c78881a72d73.zip
    Archive SHA-256: 7393a7454493c0acae06b7425c255bd75976b1790ca8be2e32e1bb43cadeef30

  span-lite
    Repository:     https://github.com/martinmoene/span-lite
    Commit:         f63fe2974943b5f555b928b10d910e457fbb93d4  (pinned as: f63fe29)
    License:        BSL-1.0
    Source archive: span-lite-f63fe2974943b5f555b928b10d910e457fbb93d4.zip
    Archive SHA-256: c7f7859f9aa70132c1f1adaedd2b74d3d0d1e4df2748332eede4377e0cc531ff

  date
    Repository:     https://github.com/HowardHinnant/date
    Commit:         179a6b921ccd6179b5b04dce812a89f71a51b4df  (pinned as: tag v3.0.5)
    License:        MIT
    Source archive: date-179a6b921ccd6179b5b04dce812a89f71a51b4df.zip
    Archive SHA-256: 10a18a056e6dab4cc8c20a4b3c54112e29ccaa5c389ade8fd7457a80c47b9c6d

  zlib
    Repository:     https://github.com/madler/zlib
    Commit:         da607da739fa6047df13e66a2af6b8bec7c2a498  (pinned as: tag v1.3.2)
    License:        Zlib
    Source archive: zlib-da607da739fa6047df13e66a2af6b8bec7c2a498.zip
    Archive SHA-256: 31fd9fee98812abcf147d0e103bc4d2f983c35a8d7a807a328a299f3a74e0050

  Note on melonDS: the build file names a branch, not a commit. The public activity log
  of that branch shows only its creation on 2026-09-15 at the commit listed above.

3. pygame-ce (LGPL-2.1-or-later library of the Windows application)
-------------------------------------------------------------------
Version:         2.5.8, unmodified binary wheel from https://pypi.org/project/pygame-ce/
Repository:      https://github.com/pygame-community/pygame-ce (tag 2.5.8)
Source archive:  pygame_ce-2.5.8.tar.gz
Archive SHA-256: 3c8e69088ead310037972c391306ea58e74d7296b35d1890067749235fd554ba
The library consists of separate files in the folder _internal/pygame and can be replaced.

4. Compiler runtime
-------------------
The Windows cores statically contain runtime code of MinGW-w64 and of Zig 0.14.1 / LLVM libc++, the Android cores of LLVM libc++.
Sources: https://www.mingw-w64.org, https://ziglang.org, https://llvm.org

```
