@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title MichiLive - Release candidate build

echo ==========================================
echo  MichiLive - Release candidate build
 echo ==========================================

if not exist "main.py" goto :missing_main
if exist "legal\INTERNAL_ONLY.txt" (
  echo [ERREUR] Retirer legal\INTERNAL_ONLY.txt du dossier RC avant la compilation.
  goto :failed
)
if not exist "requirements.txt" goto :missing_req
for %%D in (assets themes lang legal) do (
  if not exist "%%D\" (
    echo [ERREUR] Dossier manquant : %%D
    goto :failed
  )
)
for %%F in (LICENSE.txt THIRD_PARTY_NOTICES.txt SOURCE_CODE.txt ASSET_LICENSES.txt) do (
  if not exist "legal\%%F" goto :failed
)
if not exist "assets\michilive_app.ico" (
  echo [ERREUR] Icone manquante : assets\michilive_app.ico
  goto :failed
)

if not exist ".venv-build\Scripts\python.exe" (
  echo [INFO] Creation de l'environnement de build...
  echo [ERREUR] Utiliser l environnement de build audite existant.
  goto :failed
)
set "PY=.venv-build\Scripts\python.exe"
"%PY%" -m pip check
if errorlevel 1 goto :failed
"%PY%" verify_audited_build.py
if errorlevel 1 goto :failed

REM Conserver la disposition validee par le build DEBUG.
REM Ne pas ajouter config.json, .env, tokens, logs ou autres donnees personnelles.
for /f "delims=" %%V in ('"%PY%" version.py') do set "APP_VERSION=%%V"
if not defined APP_VERSION goto :failed
set "ARCHIVE=MichiLive_%APP_VERSION%_Portable.zip"
"%PY%" -m PyInstaller --noconfirm --clean MichiLive.spec
if errorlevel 1 goto :failed
if not exist "dist\MichiLive\MichiLive.exe" goto :failed
".venv-build\Scripts\python.exe" verify_distribution.py
if errorlevel 1 goto :failed

for %%F in (LICENSE.txt THIRD_PARTY_NOTICES.txt SOURCE_CODE.txt ASSET_LICENSES.txt) do (
  if not exist "dist\MichiLive\legal\%%F" goto :failed
)
REM Un ZIP propre cree a partir du dossier compile uniquement.
REM La verification des secrets ci-dessous vise les fichiers courants : elle ne remplace pas une revue manuelle.
for %%F in ("dist\MichiLive\config.json" "dist\MichiLive\.env" "dist\MichiLive\tokens.json") do (
  if exist %%F (
    echo [ERREUR] Fichier potentiellement sensible detecte : %%~F
    goto :failed
  )
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $dest=Join-Path (Get-Location) $env:ARCHIVE; if(Test-Path $dest){Remove-Item $dest -Force}; Compress-Archive -Path 'dist\MichiLive' -DestinationPath $dest -CompressionLevel Optimal"
if errorlevel 1 goto :failed

echo.
echo [OK] Application : dist\MichiLive\MichiLive.exe
echo [OK] Archive : %ARCHIVE%
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $h=Get-FileHash -Algorithm SHA256 -LiteralPath $env:ARCHIVE; ($h.Hash.ToLower()+'  '+$env:ARCHIVE) | Set-Content -Encoding ascii -LiteralPath ($env:ARCHIVE+'.sha256')"
if errorlevel 1 goto :failed
echo [IMPORTANT] Tester le .exe, puis verifier le ZIP avant partage.
echo [IMPORTANT] Garder le build DEBUG pour les diagnostics.
pause
exit /b 0

:missing_main
echo [ERREUR] Placer ce script a cote de main.py.
goto :failed
:missing_req
echo [ERREUR] requirements.txt absent.
goto :failed
:failed
echo.
echo [ERREUR] Build ou creation de l'archive interrompu.
pause
exit /b 1
