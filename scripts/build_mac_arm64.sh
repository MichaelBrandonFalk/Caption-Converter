#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 -m pip install --upgrade pip
python3 -m pip install 'pyinstaller>=6,<7' .
python3 -m PyInstaller --noconfirm --clean packaging/caption_converter.spec
ditto -c -k --sequesterRsrc --keepParent "dist/Caption Converter.app" "dist/Caption-Converter-macos-arm64.zip"
python3 scripts/release_tools.py verify --os macos --file dist/Caption-Converter-macos-arm64.zip
echo "Created dist/Caption-Converter-macos-arm64.zip"
