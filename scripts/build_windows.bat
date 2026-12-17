@echo off
setlocal
cd /d "%~dp0.."
python -m pip install --upgrade pip
if errorlevel 1 exit /b 1
python -m pip install "pyinstaller>=6,<7" .
if errorlevel 1 exit /b 1
python -m PyInstaller --noconfirm --clean packaging/caption_converter.spec
if errorlevel 1 exit /b 1
copy /Y build\app-version.json dist\app-version.json
if errorlevel 1 exit /b 1
copy /Y src\caption_converter\resources\app_icon.png dist\app_icon.png
if errorlevel 1 exit /b 1
powershell -NoProfile -Command "Compress-Archive -Path 'dist/Caption Converter.exe','dist/app-version.json','dist/app_icon.png' -DestinationPath 'dist/Caption-Converter-windows-x64.zip' -Force"
if errorlevel 1 exit /b 1
python scripts/release_tools.py verify --os windows --file dist/Caption-Converter-windows-x64.zip
if errorlevel 1 exit /b 1
echo Windows build created in dist\Caption-Converter-windows-x64.zip
