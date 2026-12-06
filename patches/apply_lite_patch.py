#!/usr/bin/env python3
"""
Mudlet 4.15.1 "Lite" feature-removal patch.
Applied to a fresh checkout of Mudlet/Mudlet @ Mudlet-4.15.1.

Strategy (keeps the build reliable):
  - Updater / 3D Mapper / variable splash : WITH_* env vars (in workflow)
    (bundled Ubuntu/Vera fonts are intentionally kept: WITH_FONTS=YES)
  - TextToSpeech : `QT -= texttospeech` + no module installed
  - Hunspell     : header stubs (no-op) + unlink real lib + no DLL packaged
  - IRC / Discord: menu entries removed from main_window.ui and their slots
                   turned into no-ops, so the features are unreachable. The
                   classes still compile/link (they are deeply intertwined with
                   Host/mudlet.cpp), which avoids fragile source surgery.

Usage:
  python apply_lite_patch.py <path-to-Mudlet-checkout>
"""

import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.getcwd()
log = []


def read(rel):
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        raise FileNotFoundError(f"Expected file missing: {p}")
    with open(p, "r", encoding="utf-8", errors="surrogateescape") as f:
        return f.read()


def write(rel, text):
    p = os.path.join(ROOT, rel)
    with open(p, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)


def sub(rel, pattern, repl, flags=0, required=False, label=None):
    src = read(rel)
    new, n = re.subn(pattern, repl, src, flags=flags)
    tag = label or pattern
    if n == 0:
        if required:
            raise RuntimeError(f"[FATAL] no match for {tag!r} in {rel}")
        log.append(f"[WARN] no match for {tag!r} in {rel}")
    else:
        log.append(f"[OK]   {tag!r}: {n} replacement(s) in {rel}")
        write(rel, new)
    return n


# ---------------------------------------------------------------------------
# 1. src/mudlet.pro -- build-level changes
# ---------------------------------------------------------------------------
PRO = "src/mudlet.pro"

# Comment out the TextToSpeech qtHaveModule block (best effort); the
# authoritative removal is `QT -= texttospeech` appended below.
sub(PRO, r"qtHaveModule\s*\(\s*texttospeech\s*\)\s*\{[^}]*\}",
    "# LITE: TextToSpeech module disabled", re.S, required=False,
    label="texttospeech module block")

# --- MSYS2/UCRT64 library name adaptation ----------------------------------
# Mudlet 4.15.1's qmake expects the appveyor MinGW layout. Under MSYS2 UCRT64:
#   * PCRE import lib is libpcre.dll.a -> link flag must be -lpcre (not -lpcre-1)
#   * lua51 import lib is liblua5.1.dll.a, header in include/lua5.1 (the
#     MSYS2 branch of mudlet.pro already uses -llua5.1 / include/lua5.1, which
#     is selected by WITH_MAIN_BUILD_SYSTEM=NO in the workflow).
sub(PRO, r"-lpcre-1", "-lpcre", label="pcre link name -> -lpcre")

STUBS = os.path.abspath(os.path.join(os.path.dirname(__file__), "stubs")).replace("\\", "/")
append = [
    "",
    "# ===== LITE build: feature removal (appended by apply_lite_patch.py) =====",
    "# Disable the Qt TextToSpeech module:",
    "QT -= texttospeech",
    "",
    "# Drop Hunspell from the link line and redirect its headers to no-op stubs:",
    "PKGCONFIG -= hunspell",
    "LIBS -= -lhunspell-1.6 -lhunspell-1.7 -llibhunspell-1.7 -lhunspell",
    "INCLUDEPATH = " + STUBS + " $$INCLUDEPATH",
    "",
    "# MSYS2's GCC defaults to C23, which rejects old-style function pointer",
    "# declarations in bundled Oniguruma (st.c/regparse.c). Force gnu11, which",
    "# is what Mudlet 4.15.1 was originally built against:",
    "QMAKE_CFLAGS += -std=gnu11",
    "QMAKE_CXXFLAGS += -std=gnu++17",
    "",
    "# Reduce compiler memory usage: Mudlet forces -O3, which makes cc1plus",
    "# consume 4-5GB on the big files and exhausts the GitHub runner's 7GB RAM.",
    "# -O1 cuts memory usage roughly in half with negligible impact on a GUI app:",
    "QMAKE_CXXFLAGS_RELEASE -= -O3",
    "QMAKE_CXXFLAGS_RELEASE -= -O2",
    "QMAKE_CXXFLAGS_RELEASE += -O1",
    "QMAKE_CFLAGS_RELEASE -= -O3",
    "QMAKE_CFLAGS_RELEASE -= -O2",
    "QMAKE_CFLAGS_RELEASE += -O1",
    "# =======================================================================",
    "",
]
with open(os.path.join(ROOT, PRO), "a", encoding="utf-8") as _f:
    _f.write("\n".join(append))
log.append(f"[OK]   appended LITE config to {PRO} (stub dir: {STUBS})")

# ---------------------------------------------------------------------------
# 2. src/ui/main_window.ui -- remove IRC/Discord menu entries
# ---------------------------------------------------------------------------
UI = "src/ui/main_window.ui"
for action in ["actionIRC", "actionDiscord", "actionMudletDiscord", "actionLiveHelpChat",
               "dactionIRC", "dactionDiscord", "dactionMudletDiscord", "dactionLiveHelpChat"]:
    # Removing only <addaction .../> keeps the <action> definition, so uic
    # still generates ui->dactionIRC and mudlet.cpp keeps compiling.
    sub(UI, rf"\s*<addaction\s+name=\"{action}\"\s*/>\s*\n", "\n",
        required=False, label=f"menu entry {action}")

# ---------------------------------------------------------------------------
# 3. src/mudlet.cpp -- turn IRC/Discord slots into no-ops
# ---------------------------------------------------------------------------
CPP = "src/mudlet.cpp"

# Replace each slot body with a no-op. The body regex is non-greedy up to a
# closing brace at column 0 (Mudlet uses 4-space indentation for nested braces).
for slot in ["slot_irc", "slot_discord", "slot_mudlet_discord"]:
    pat = rf"(void mudlet::{slot}\(\)\s*\{{\n).*?(\n\}})"
    n = sub(CPP, pat, r"\1    // LITE: feature disabled\n\2", re.S,
            required=False, label=f"no-op {slot}")
    if n == 0:
        # Fallback: match a one-line or differently formatted definition.
        sub(CPP, rf"(void mudlet::{slot}\(\)\s*\{{)[^\n]*(\}})",
            r"\1 /* LITE: disabled */ \2", required=False,
            label=f"no-op {slot} (fallback)")

# Hide the Discord toolbar button (QToolButton created in mudlet::mudlet()).
# Keep all objects/actions alive to avoid null derefs; just don't show it.
sub(CPP, r"(mpButtonDiscord->setAutoRaise\(true\);)",
    r"\1\n    mpButtonDiscord->setVisible(false); // LITE: hide Discord toolbar button",
    required=False, label="hide Discord toolbar button")

# ---------------------------------------------------------------------------
# 4. src/TLuaInterpreter.cpp -- fix resetProfile Lua state leak (upstream #9110)
# ---------------------------------------------------------------------------
# resetProfile() calls initLuaGlobals() again on the same TLuaInterpreter.
# Without closing the previous state first, the whole Lua heap (scripts, room
# tables, closures, triggers) leaks on every reset. Upstream 4.21.0 fixed this
# by closing the old state before creating a new one. The constructor sets
# pGlobalLua = nullptr before the first initLuaGlobals() call, so the guard is
# safe on first use.
LUA = "src/TLuaInterpreter.cpp"
# 4.15.1 uses pGlobalLua = newstate(); (Mudlet's own wrapper). Newer versions
# use luaL_newstate(). Match either form.
fix_pat = (
    r"(void TLuaInterpreter::initLuaGlobals\(\)\s*\{\s*\n)"
    r"(\s*)(pGlobalLua\s*=\s*(?:newstate|luaL_newstate)\(\)\s*;)"
)
fix_repl = (
    r"\1"
    r"\2// FIX: close the previous Lua state to avoid leaking it on resetProfile()\n"
    r"\2if (pGlobalLua) {\n"
    r"\2    lua_close(pGlobalLua);\n"
    r"\2}\n"
    r"\2\3"
)
n = sub(LUA, fix_pat, fix_repl, required=True,
        label="close old lua_State in initLuaGlobals (leak fix)")
if n == 0:
    raise RuntimeError(
        "FATAL: could not locate 'pGlobalLua = newstate()/luaL_newstate();' in "
        "TLuaInterpreter::initLuaGlobals(). Refusing to build with the leak unfixed.")

# --- Fix Windows Lua module search path for the MSYS2 build -----------------
# Upstream 4.15.1 only adds the application directory to package.cpath/path on
# Windows when INCLUDE_MAIN_BUILD_SYSTEM is defined (the AppVeyor/Qt-SDK build).
# Our build uses WITH_MAIN_BUILD_SYSTEM=NO, so that branch is compiled out and
# the ONLY cpath entries left are the profile dir and Lua's compiled-in
# defaults ("./?.dll" = process CWD, "../lib/lua/5.1" = exe's parent). None of
# them point at the exe directory where we deploy lfs/yajl/rex_pcre/luasql/
# utf8/zip DLLs. Result: every module fails to load and LuaGlobal.lua aborts.
# Patch the Windows branch so it is taken for ALL Windows builds and searches
# the real application directory (appPath), matching what Linux/macOS already
# do. Harmless when INCLUDE_MAIN_BUILD_SYSTEM is set (appended before the old
# hardcoded path, which simply never matches).
win_path_pat = (
    r"#elif defined\(Q_OS_WIN32\) && defined\(INCLUDE_MAIN_BUILD_SYSTEM\)\s*\n"
    r"\s*// For CI builds or users/developers using the setup-windows-sdk\.ps1 method:\s*\n"
    r'\s*additionalCPaths << qsl\("C:\\\\Qt\\\\Tools\\\\mingw730_32\\\\lib\\\\lua\\\\5\.1\\\\\?\.dll"\);\s*\n'
    r"#endif"
)
win_path_repl = (
    "#elif defined(Q_OS_WIN32)\n"
    "    // LITE: search the real application directory for Lua modules on every\n"
    "    // Windows build. Upstream gated this on INCLUDE_MAIN_BUILD_SYSTEM (the\n"
    "    // AppVeyor build) but our MSYS2 build needs it too - without it the\n"
    "    // deployed lfs/yajl/rex_pcre/luasql/utf8/zip DLLs are never found.\n"
    '    additionalCPaths << qsl("%1/?.dll").arg(appPath);\n'
    '    additionalLuaPaths << qsl("%1/?.lua").arg(appPath);\n'
    "#endif"
)
n = sub(LUA, win_path_pat, win_path_repl, required=True,
        label="Windows: add appPath to Lua cpath/path for MSYS2 build")
if n == 0:
    raise RuntimeError(
        "FATAL: could not locate the Q_OS_WIN32/INCLUDE_MAIN_BUILD_SYSTEM Lua "
        "path block in TLuaInterpreter.cpp. Lua modules would not load; "
        "refusing to build.")

# ---------------------------------------------------------------------------
# 5. src/mudlet-lua/lua/LuaGlobal.lua -- drop GUI/GMCP modules Mudlet still needs
# ---------------------------------------------------------------------------
# Mudlet's global loader loads every Geyser file plus GMCP/DebugTools/TTS/
# CursorShapes at startup. Most of that is unreachable for a pure-Lua bot, but
# two dependencies must be preserved:
#   * DB.lua does `require "DebugTools"` when the global `display` helper is
#     missing, so DebugTools.lua has to stay in the loader (and on disk),
#     otherwise the whole LuaGlobal load aborts with "module 'DebugTools' not
#     found" and Mudlet reports a corrupt installation.
#   * GUIUtils.lua calls `Geyser.Color.parse()` in its colour helpers, which
#     needs the `Geyser.Color` table. GeyserColor.lua is self-contained, so keep
#     just that one file plus an empty `Geyser` namespace table.
# Everything else (the 20 remaining Geyser widgets, GMCP, TTS, CursorShapes) is
# dropped.
LUA_GLOBAL = "src/mudlet-lua/lua/LuaGlobal.lua"
KEEP_GEYSER = {"geyser/GeyserColor.lua"}
DROP_EXTRA = {"GMCP.lua", "TTSValues.lua", "CursorShapes.lua"}
src = read(LUA_GLOBAL)
lines = src.splitlines(keepends=True)
kept = []
dropped = []
for line in lines:
    stripped = line.strip().strip(",").strip('"')
    if stripped.startswith("geyser/") and stripped not in KEEP_GEYSER:
        dropped.append(stripped)
        continue
    if stripped in DROP_EXTRA:
        dropped.append(stripped)
        continue
    kept.append(line)
if dropped:
    write(LUA_GLOBAL, "".join(kept))
    log.append(f"[OK]   removed {len(dropped)} unused Lua modules from loader: {', '.join(dropped)}")
else:
    log.append("[WARN] no unused Lua modules found in LuaGlobal loader list")

# GeyserColor.lua starts with `Geyser.Color = {}`, so the namespace table must
# exist before the loader runs. Create it right before the `packages` table.
sub(
    LUA_GLOBAL,
    r"\nlocal packages = \{",
    "\n-- LITE: GeyserColor.lua only needs the Geyser namespace table.\n"
    "Geyser = Geyser or {}\n\nlocal packages = {",
    required=True,
    label="define empty Geyser namespace for GeyserColor.lua",
)

# Guard: no module that is still loaded may require a file we removed. This is
# exactly how the DebugTools breakage slipped through before.
kept_modules = []
for ln in kept:
    m = re.match(r'^\s*"([\w./-]+\.lua)",?\s*$', ln)
    if m:
        kept_modules.append(m.group(1))
dropped_names = {
    os.path.splitext(os.path.basename(name))[0] for name in dropped
}
for module in kept_modules:
    body = read("src/mudlet-lua/lua/" + module)
    for target in re.findall(r'require\s*\(?\s*["\']([\w_.]+)["\']', body):
        if target in dropped_names:
            raise RuntimeError(
                f"FATAL: {module} still requires '{target}', which was removed "
                f"from LuaGlobal's loader list. Keep that module instead.")
log.append(f"[OK]   no kept Lua module requires a removed module "
           f"({len(kept_modules)} modules checked)")

# ---------------------------------------------------------------------------
# 6. src/mudlet.qrc -- drop bundled packages and MUD-specific icons
# ---------------------------------------------------------------------------
# These are embedded into the executable as Qt resources. None of them are
# reachable by the embedded JHL bot. Dropping them shrinks the binary and
# removes menu entries for third-party MUD packages.
QRC = "src/mudlet.qrc"
qrc_before = set(re.findall(r'<file(?:\s+alias="[^"]*")?>([^<]+)</file>', read(QRC)))
qrc_drop = [
    r"\s*<file>CF-loader\.xml</file>\s*\n",
    r"\s*<file>deleteOldProfiles\.xml</file>\s*\n",
    r"\s*<file>echo\.xml</file>\s*\n",
    r"\s*<file>run-lua-code-v4\.xml</file>\s*\n",
    r"\s*<file>run-tests\.xml</file>\s*\n",
    r"\s*<file>mudlet-mapper\.xml</file>\s*\n",
    r"\s*<file>mudlet-lua/lua/generic-mapper/generic_mapper\.xml</file>\s*\n",
    r'\s*<file alias="materiaMagicaIcon">[^<]*</file>\s*\n',
    r"\s*<file>Mudlet_splashscreen_(?:development|ptb)\.png</file>\s*\n",
]
for pat in qrc_drop:
    sub(QRC, pat, "\n", required=False, label=f"drop qrc entry {pat[:40]}")
# Drop all MUD-vendor logos (third-party game icons) and Discord/IRC assets.
# NOTE: chronometer.png is NOT a vendor logo -- it is Mudlet's own Timers
# toolbar icon (mudlet.cpp: QAction(QIcon(":/icons/chronometer.png")), "Timers").
sub(QRC, r'\s*<file>icons/(?:120x30RoDLogo|3klogo|3slogo|aardwolf_mud|achaea_120_30|'
         r'aetolia_120_30|avalon|batmud_mud|carrionfields|clessidra|'
         r'cleftofdimensions|coremud_icon|fiery_mud|generic_mud|gw2|imperian_120_30|'
         r'legendsofthejedi_120x30|luminari_icon|lusternia_120_30|midnightsun2|mume|'
         r'reinosdeleyenda_mud|Slothmud|stickmud_icon|wotmudicon|zombiemud)'
         r'\.(?:png|jpg)</file>\s*\n',
    "\n", required=False, label="drop bundled MUD vendor logos")
sub(QRC, r'\s*<file>icons/(?:Discord-[^<]*|mudlet_discord|mudlet_irc|Patreon_Mark_Primary)'
         r'\.(?:png|jpg)</file>\s*\n',
    "\n", required=False, label="drop Discord/IRC/Patreon icons")

# Guard: an icon we dropped from mudlet.qrc must not be referenced by Mudlet's
# own C++/UI code. (chronometer.png -- the Timers toolbar icon -- once slipped
# through the vendor-logo list and left the toolbar button iconless.) Icons
# that upstream itself never bundled (QIcon::fromTheme fallbacks like
# edit-copy.png) are not in qrc_before, so they never trigger this guard.
qrc_after = set(re.findall(r'<file(?:\s+alias="[^"]*")?>([^<]+)</file>', read(QRC)))
dropped_icons = {path.rsplit("/", 1)[-1] for path in qrc_before - qrc_after}
missing_icons = set()
checked_icons = set()
for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "src")):
    for fn in files:
        if not fn.endswith((".cpp", ".h", ".ui")):
            continue
        with open(os.path.join(dirpath, fn), "r", encoding="utf-8",
                  errors="surrogateescape") as f:
            body = f.read()
        for icon in re.findall(r'":/icons/([\w.-]+\.(?:png|jpg|svg))"', body):
            checked_icons.add(icon)
            if icon in dropped_icons:
                missing_icons.add(icon)
if missing_icons:
    # Vendor logos and Discord/IRC/Patreon assets are deliberately dropped even
    # though code still mentions them (profile icon picker, disabled menus):
    # a blank icon there is harmless. Anything else is a real regression.
    deliberate_icon_re = re.compile(
        r"^(?:120x30RoDLogo|3klogo|3slogo|aardwolf_mud|achaea_120_30|aetolia_120_30|"
        r"avalon|batmud_mud|carrionfields|clessidra|cleftofdimensions|coremud_icon|"
        r"fiery_mud|generic_mud|gw2|imperian_120_30|legendsofthejedi_120x30|"
        r"luminari_icon|lusternia_120_30|midnightsun2|mume|reinosdeleyenda_mud|"
        r"Slothmud|stickmud_icon|wotmudicon|zombiemud)\.(?:png|jpg)$"
        r"|^Discord-|^mudlet_discord\.|^mudlet_irc\.|^Patreon_Mark_Primary\.")
    unexpected = {i for i in missing_icons if not deliberate_icon_re.match(i)}
    if unexpected:
        raise RuntimeError(
            "FATAL: icons dropped from mudlet.qrc are still referenced by Mudlet's "
            "own code: " + ", ".join(sorted(unexpected)))
log.append(f"[OK]   none of the {len(dropped_icons)} dropped qrc entries is "
           f"referenced by Mudlet's own code ({len(checked_icons)} icon literals checked)")

print("\n".join(log))
print(f"\n[LITE PATCH] Applied to {ROOT}")
