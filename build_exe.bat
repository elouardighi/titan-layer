@echo off
setlocal
cd /d "%~dp0"
title TITAN LAYER - build executable

echo Building dashboard...
pushd web
call npm run build || (popd & exit /b 1)
popd

echo Building TITAN LAYER.exe ...
python -m PyInstaller --noconfirm --clean --onefile ^
  --name "TITAN LAYER" ^
  --icon "assets\titan-layer.ico" ^
  --hidden-import titan_layer.server ^
  --hidden-import uvicorn.logging ^
  --hidden-import uvicorn.loops.auto ^
  --hidden-import uvicorn.protocols.http.auto ^
  --hidden-import uvicorn.protocols.websockets.auto ^
  --hidden-import uvicorn.lifespan.on ^
  --collect-submodules titan_layer ^
  --add-data "web/dist;web/dist" ^
  app_entry.py || exit /b 1

echo.
echo Built dist\TITAN LAYER.exe
echo Copy it into the application folder (next to models\, vendor\, web\, configs\) and run it.
pause
