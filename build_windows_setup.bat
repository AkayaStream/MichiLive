@echo off
setlocal EnableExtensions
cd /d "%~dp0"
if not exist "dist\MichiLive\MichiLive.exe" goto :failed
if not exist "assets\michilive_app.ico" goto :failed
if not exist "MichiLive.iss" goto :failed
if not exist ".venv-build\Scripts\python.exe" goto :failed
".venv-build\Scripts\python.exe" verify_distribution.py
if errorlevel 1 goto :failed
set "ISCC="
for %%D in ("%ProgramFiles%\Inno Setup 7" "%ProgramFiles(x86)%\Inno Setup 7" "%LOCALAPPDATA%\Programs\Inno Setup 7" "%ProgramFiles%\Inno Setup 6" "%ProgramFiles(x86)%\Inno Setup 6") do if not defined ISCC if exist "%%~D\ISCC.exe" set "ISCC=%%~D\ISCC.exe"
if not defined ISCC for /f "delims=" %%I in ('where ISCC.exe 2^>nul') do if not defined ISCC set "ISCC=%%I"
if not defined ISCC set /p "ISCC=Chemin complet vers ISCC.exe (sans guillemets) : "
if not exist "%ISCC%" goto :failed
set "APP_VERSION="
set "WIN_VERSION="
set "VERSION_TMP=%TEMP%\MichiLive_version_%RANDOM%_%RANDOM%.txt"
".venv-build\Scripts\python.exe" version.py > "%VERSION_TMP%"
if errorlevel 1 goto :version_failed
set /p APP_VERSION=<"%VERSION_TMP%"
".venv-build\Scripts\python.exe" -c "import version; print('.'.join(map(str,version.WINDOWS_VERSION)))" > "%VERSION_TMP%"
if errorlevel 1 goto :version_failed
set /p WIN_VERSION=<"%VERSION_TMP%"
del "%VERSION_TMP%"
if not defined APP_VERSION goto :failed
if not defined WIN_VERSION goto :failed
for %%F in (config.json .env tokens.json) do if exist "dist\MichiLive\%%F" goto :failed
"%ISCC%" /DAppVersion=%APP_VERSION% /DWinVersion=%WIN_VERSION% "MichiLive.iss"
if errorlevel 1 goto :failed
set "SETUP=dist\installer\MichiLive_Setup_%APP_VERSION%.exe"
if not exist "%SETUP%" goto :failed
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $h=Get-FileHash -Algorithm SHA256 -LiteralPath $env:SETUP; ($h.Hash.ToLower()+'  '+[IO.Path]::GetFileName($env:SETUP)) | Set-Content -Encoding ascii -LiteralPath ($env:SETUP+'.sha256'); $h.Hash"
if errorlevel 1 goto :hash_failed
if not exist "%SETUP%.sha256" goto :hash_failed
echo [OK] %SETUP%
echo [OK] %SETUP%.sha256
echo [IMPORTANT] RC candidate - publication sur validation finale uniquement.
pause
exit /b 0
:version_failed
if defined VERSION_TMP if exist "%VERSION_TMP%" del "%VERSION_TMP%"
echo [ERREUR] Lecture de version.py impossible.
goto :failed
:hash_failed
echo [ERREUR] Generation du SHA-256 impossible.
goto :failed
:failed
echo [ERREUR] Verifier le build portable, les fichiers et le chemin ISCC.exe.
pause
exit /b 1
