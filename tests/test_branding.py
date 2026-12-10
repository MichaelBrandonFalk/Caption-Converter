"""Check the approved logo stays consistent across native and browser assets."""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / 'packaging/icons'
spec = importlib.util.spec_from_file_location('branding_release', ROOT / 'scripts/release_tools.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class BrandingTests(unittest.TestCase):
    def test_exports_match_approved_source_and_recorded_hashes(self):
        manifest = json.loads((ICONS / 'icon_manifest.json').read_text())
        source = ROOT / 'site/assets/caption_converter_fruit_logo.png'
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), manifest['sourceSha256'])
        for name, expected in manifest['files'].items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((ICONS / name).read_bytes()).hexdigest(), expected)

    def test_native_containers_use_the_same_pixel_art_pngs(self):
        sizes = [16, 24, 32, 48, 64, 128, 256]
        self.assertEqual(release.ico_payloads((ICONS / 'app_icon.ico').read_bytes()),
                         {(ICONS / f'app_icon_{n}.png').read_bytes() for n in sizes})
        raw = (ICONS / 'app_icon.icns').read_bytes()
        self.assertEqual(raw[:4], b'icns')
        self.assertEqual(struct.unpack_from('>I', raw, 4)[0], len(raw))
        expected = dict(icp4=16, icp5=32, icp6=64, ic07=128, ic08=256, ic09=512, ic10=1024,
                        ic11=32, ic12=64, ic13=256, ic14=512)
        offset = 8
        while offset < len(raw):
            kind = raw[offset:offset + 4].decode()
            length = struct.unpack_from('>I', raw, offset + 4)[0]
            self.assertEqual(raw[offset + 8:offset + length], (ICONS / f'app_icon_{expected.pop(kind)}.png').read_bytes())
            offset += length
        self.assertEqual(expected, {})

    def test_browser_and_window_icons_are_approved_exports(self):
        for size in [32, 180, 192]:
            self.assertEqual((ROOT / f'site/assets/app_icon_{size}.png').read_bytes(), (ICONS / f'app_icon_{size}.png').read_bytes())
        self.assertEqual((ROOT / 'site/assets/favicon.ico').read_bytes(), (ICONS / 'app_icon.ico').read_bytes())
        self.assertEqual((ROOT / 'src/caption_converter/resources/app_icon.png').read_bytes(), (ICONS / 'app_icon_256.png').read_bytes())
        html = (ROOT / 'site/index.html').read_text()
        for path in ['assets/favicon.ico?v=fruit1', 'assets/app_icon_32.png?v=fruit1', 'assets/app_icon_180.png']:
            self.assertIn(path, html)
        for size in [16, 24, 32, 48, 64, 128, 180, 192, 256, 512, 1024]:
            raw = (ICONS / f'app_icon_{size}.png').read_bytes()
            self.assertEqual(raw[:8], b'\x89PNG\r\n\x1a\n')
            self.assertEqual(struct.unpack_from('>II', raw, 16), (size, size))
            self.assertEqual(raw[25], 6)  # RGBA, including transparency.

    def test_wrong_icon_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'fruit logo'):
            release.assert_icon(b'old generic icon', 'app_icon_256.png')

    def test_gui_sets_default_icon_without_changing_conversion(self):
        from caption_converter.gui import CaptionConverterApp
        root = MagicMock()
        with patch('caption_converter.gui.tk.PhotoImage') as image, patch('caption_converter.gui.tk.BooleanVar'), patch('caption_converter.gui.tk.StringVar'), patch.object(CaptionConverterApp, '_build_styles'), patch.object(CaptionConverterApp, '_build_layout'):
            app = CaptionConverterApp(root)
        image.assert_called_once_with(master=root, file=str(ROOT / 'src/caption_converter/resources/app_icon.png'))
        root.iconphoto.assert_called_once_with(True, app._window_icon)


if __name__ == '__main__':
    unittest.main()
