# Preserve existing executable and package identities; stamp the canonical version.
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
sys.path.insert(0, str(root / 'scripts'))
from release_tools import APP_NAME, MAC_BUNDLE_ID, version, write_metadata
write_metadata()
release_version = version()
windows = sys.platform == 'win32'
macos = sys.platform == 'darwin'
name = APP_NAME if windows or macos else 'caption-converter'
a = Analysis([str(root / 'app.py')], pathex=[str(root / 'src')],
    binaries=[], datas=[(str(root / 'src/caption_converter/resources/app_icon.png'), 'caption_converter/resources')]
        + collect_data_files('customtkinter')
        + ([] if windows else [(str(root / 'build/app-version.json'), '.')]),
    hiddenimports=['PIL._tkinter_finder'], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
if windows:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=name,
        console=False, version=str(root / 'build/windows-version.txt'),
        icon=str(root / 'packaging/icons/app_icon.ico'))
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=not macos)
    coll = COLLECT(exe, a.binaries, a.datas, name=name)
    if macos:
        app = BUNDLE(coll, name=APP_NAME + '.app', icon=str(root / 'packaging/icons/app_icon.icns'),
            bundle_identifier=MAC_BUNDLE_ID, version=release_version,
            info_plist={'CFBundleVersion': release_version, 'CFBundleShortVersionString': release_version,
                'SweetSuiteAppId': 'subtitle-converter'})
