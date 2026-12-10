import importlib.util
import json
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location('release_tools', Path(__file__).parents[1] / 'scripts/release_tools.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseMetadataTests(unittest.TestCase):
    def record(self, **changes):
        record = {'version': '1.1.2', 'os': 'macos', 'arch': 'arm64', 'format': 'zip',
                  'url': 'https://github.com/MichaelBrandonFalk/Caption-Converter/releases/download/v1.1.2/Caption-Converter-macos-arm64.zip', 'sha256': 'a' * 64}
        return dict(record, **changes)

    def manifest(self, records=None):
        return {'schemaVersion': 1, 'appId': 'subtitle-converter', 'name': 'Subtitle Converter', 'downloads': records or [self.record()]}

    def test_canonical_version_and_tag_match(self):
        with patch.dict(os.environ, {'GITHUB_REF_TYPE': 'tag', 'GITHUB_REF_NAME': 'v' + release.version()}):
            self.assertRegex(release.version(), r'^\d+\.\d+\.\d+$')
        with patch.dict(os.environ, {'GITHUB_REF_TYPE': 'tag', 'GITHUB_REF_NAME': 'v0.0.0'}):
            self.assertRaises(ValueError, release.version)
        for value in ['0.0.0', '01.1.2', '1.2', 'v1.1.2', '1.1.2-beta', None]:
            with self.subTest(value=value):
                self.assertRaises(ValueError, release.validate_version, value)

    def test_generated_metadata_uses_one_real_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'pyproject.toml').write_text('version = "1.12.3"\n')
            with patch.object(release, 'ROOT', root), patch.dict(os.environ, {'GITHUB_REF_TYPE': 'branch'}):
                release.write_metadata()
            self.assertEqual(json.loads((root / 'build/app-version.json').read_text()), {'appId': 'subtitle-converter', 'version': '1.12.3', 'name': 'Caption Converter'})
            resource = (root / 'build/windows-version.txt').read_text()
            self.assertIn('prodvers=(1, 12, 3, 0)', resource)
            self.assertIn("StringStruct('ProductVersion', '1.12.3')", resource)
            self.assertNotIn('0.0.0', resource)

    def test_schema_rejects_unsafe_or_inaccurate_records(self):
        release.validate_manifest(self.manifest())
        changes = [{'version': '0.0.0'}, {'sha256': '<placeholder>'}, {'arch': 'amd64'}, {'os': 'mac'},
                   {'url': 'http://example.com/app.zip'}, {'url': 'https://github.com/MichaelBrandonFalk/Caption-Converter/releases/latest/download/app.zip'}, {'format': 'exe'}]
        for change in changes:
            with self.subTest(change=change):
                self.assertRaises(ValueError, release.validate_manifest, self.manifest([self.record(**change)]))
        self.assertRaises(ValueError, release.validate_manifest, self.manifest([self.record(), self.record()]))
        wrong = self.manifest(); wrong['appId'] = 'caption-converter'
        self.assertRaises(ValueError, release.validate_manifest, wrong)

    def test_no_manifest_downgrade_or_changed_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'manifest.json'
            release.save_manifest(self.manifest(), path)
            original = path.read_bytes()
            self.assertRaises(ValueError, release.save_manifest, self.manifest([self.record(version='1.1.1')]), path)
            self.assertRaises(ValueError, release.save_manifest, self.manifest([self.record(sha256='b' * 64)]), path)
            self.assertEqual(path.read_bytes(), original)

    def test_mac_archive_metadata_and_architecture(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'mac.zip'
            prefix = 'Caption Converter.app/Contents/'
            def create(identifier=release.MAC_BUNDLE_ID, version='1.1.2', cpu=b'\x0c\x00\x00\x01'):
                with zipfile.ZipFile(path, 'w') as archive:
                    archive.writestr(prefix + 'Info.plist', plistlib.dumps({'CFBundleIdentifier': identifier, 'CFBundleShortVersionString': version, 'CFBundleVersion': version, 'CFBundleIconFile': 'app_icon.icns'}))
                    archive.writestr(prefix + 'Resources/app-version.json', json.dumps(release.sidecar('1.1.2')))
                    archive.writestr(prefix + 'Resources/app_icon.icns', (release.ROOT / 'packaging/icons/app_icon.icns').read_bytes())
                    archive.writestr(prefix + 'Resources/caption_converter/resources/app_icon.png', (release.ROOT / 'packaging/icons/app_icon_256.png').read_bytes())
                    archive.writestr(prefix + 'MacOS/Caption Converter', b'\xcf\xfa\xed\xfe' + cpu)
            create(); release.verify_package(path, 'macos', '1.1.2')
            create(version='0.0.0'); self.assertRaises(ValueError, release.verify_package, path, 'macos', '1.1.2')
            create(identifier='new.identity'); self.assertRaises(ValueError, release.verify_package, path, 'macos', '1.1.2')
            create(cpu=b'\x07\x00\x00\x01'); self.assertRaises(ValueError, release.verify_package, path, 'macos', '1.1.2')

    def test_logo_release_builds_all_platforms(self):
        self.assertEqual(release.reused_downloads(), [])

    def test_promote_only_verified_matching_release_tree(self):
        run = {'status': 'completed', 'conclusion': 'success',
               'path': '.github/workflows/windows-release.yml', 'head_sha': 'a' * 40}
        names = ['check-source / test', 'build-macos', 'build-windows', 'build-linux',
                 'verify-linux (ubuntu-22.04)', 'verify-linux (ubuntu-24.04)']
        jobs = {'jobs': [{'name': name, 'conclusion': 'success'} for name in names]}
        def response(data):
            return type('Response', (), {'returncode': 0, 'stdout': json.dumps(data), 'stderr': ''})()
        with patch.object(release, 'gh', side_effect=[response(run), response(jobs)]), patch.object(release.subprocess, 'check_output', return_value='same-tree'):
            release.verify_build('123')
        with patch.object(release, 'gh', return_value=response(run)), patch.object(release.subprocess, 'check_output', side_effect=['tree-one', 'tree-two']):
            self.assertRaisesRegex(ValueError, 'differs', release.verify_build, '123')
        jobs['jobs'].pop()
        with patch.object(release, 'gh', side_effect=[response(run), response(jobs)]), patch.object(release.subprocess, 'check_output', return_value='same-tree'):
            self.assertRaisesRegex(ValueError, 'missing', release.verify_build, '123')
        self.assertRaises(ValueError, release.verify_build, '../other-run')

    def test_existing_installer_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            for filename, _, _ in release.ARTIFACTS.values():
                (Path(directory) / filename).write_bytes(b'final bytes')
            asset = {'name': release.ARTIFACTS['macos'][0], 'digest': 'sha256:' + 'f' * 64}
            response = type('Response', (), {'returncode': 0, 'stdout': json.dumps({'assets': [asset]}), 'stderr': ''})()
            with patch.object(release, 'gh', return_value=response) as gh:
                self.assertRaisesRegex(ValueError, 'overwrite', release.publish_assets, directory, 'v' + release.version())
                self.assertEqual(gh.call_count, 1)


if __name__ == '__main__':
    unittest.main()
