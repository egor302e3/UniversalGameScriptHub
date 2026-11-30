UNIVERSAL GAME SCRIPT HUB — WINDOWS AUTO-BUILD PACKAGE

This package contains:
- UniversalGameScriptHub.py: the desktop application source
- Build_EXE.bat: build the EXE locally on Windows
- .github/workflows/build-windows.yml: build the EXE on a GitHub-hosted Windows runner

OPTION A — BUILD ON YOUR WINDOWS PC
1. Install Python 3.10+ from https://www.python.org/downloads/
2. During setup, enable "Add Python to PATH".
3. Extract this ZIP.
4. Double-click Build_EXE.bat.
5. The standalone app will be created at dist\UniversalGameScriptHub.exe.

OPTION B — BUILD AUTOMATICALLY ON GITHUB (NO PYTHON INSTALL NEEDED ON YOUR PC)
1. Create/sign in to a GitHub account.
2. Create a new empty repository.
3. Upload the contents of this ZIP to the repository (including the .github folder).
4. Open the repository's Actions tab.
5. Select "Build Windows EXE" and click "Run workflow" (or wait for the first push build).
6. Open the completed workflow run, scroll to Artifacts, and download
   UniversalGameScriptHub-Windows. The EXE is inside the downloaded artifact ZIP.

IMPORTANT
- This is an automated build setup, not a precompiled EXE. A Windows runner must execute the build.
- The application provides a multi-tab editor, Python runner, optional Lua runner,
  profiles and export to official mod/plugin folders.
- Games have different mod APIs and file formats. There is no universal game script format.
- This tool does not inject code into third-party processes or bypass anti-cheat/protections.
