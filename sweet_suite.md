# Sweet Suite release integration

The app's stable Sweet Suite **appId is `subtitle-converter`**. Its catalog label is **Subtitle Converter**; its installed display name is **Caption Converter**. This repository provides package metadata and a public release manifest. It does not install Sweet Suite or add an updater.

## Public endpoints

- Active download page: https://michaelbrandonfalk.github.io/Caption-Converter/
- Active manifest: https://michaelbrandonfalk.github.io/Caption-Converter/sweet-suite-release.json
- Old download page: https://michaelbrandonfalk.github.io/Subtitle-Converter/

The old page contains JavaScript and HTML refresh redirects to the active page. It is not an HTTP redirect for arbitrary paths: `/Subtitle-Converter/sweet-suite-release.json` currently returns 404. Sweet Suite must use the active manifest URL above. Its reader and catalog changes belong in the Sweet Suite repository.

## Installed identity and layout

| Platform | Identity preserved | Version metadata | Layout |
| --- | --- | --- | --- |
| macOS ARM64 | `CFBundleIdentifier = Caption Converter`; display/name `Caption Converter` | `CFBundleShortVersionString` and `CFBundleVersion` match the release | ZIP contains `Caption Converter.app`; sidecar at `Contents/Resources/app-version.json` |
| Windows x64 | `Caption Converter.exe`; product/display name `Caption Converter` | Executable `ProductVersion` / `FileVersion`, plus adjacent `app-version.json` | Portable ZIP contains the executable and sidecar at its root |
| Linux Mint x64 | DEB package `caption-converter`; desktop launcher `caption-converter.desktop`, name `Caption Converter` | DEB `Version` and installed `dpkg-query` version | Executable `/opt/caption-converter/caption-converter`; command symlink `/usr/bin/caption-converter` |

The Mac identifier is intentionally kept exactly as previously shipped. It is a historical non-reverse-DNS identifier; changing it here would change the installed identity. Sweet Suite should also recognize the legacy display/executable **Subtitle Converter**, its previous PyInstaller identifier **Subtitle Converter**, and the older Platypus bundle identifier **org.brandonfalk.SubtitleConverter**.

Windows has always been a portable ZIP in this project. There is no existing installer, uninstall registry key, MSI ProductCode, or installed `DisplayVersion` to retain or populate. This integration does not manufacture one. Windows Settings/uninstall-registry-only discovery cannot detect this portable build; Sweet Suite's separate reader must inspect the sidecar or executable version at a discovered portable location. The sidecar must stay beside the executable.

The old Mac 1.1.1 package reports `0.0.0`, and its Windows executable has no version resource or sidecar. Treat those installed versions as unknown, not as an accurate release number. Mac 1.1.2 and later provide bundle metadata; Windows 1.1.2 and later provide PE/sidecar metadata. The existing Linux 1.1.1 package already has accurate OS metadata.

## Canonical release version

`pyproject.toml` is the canonical `MAJOR.MINOR.PATCH` source for new builds. The normal tag remains `vMAJOR.MINOR.PATCH`. `scripts/release_tools.py` rejects missing/placeholder versions and tags that disagree with that source. The PyInstaller spec derives Mac bundle fields, Windows version resources, and sidecars from it. The Linux packaging helper reads it for new DEBs. No branded UI labels or package identifiers are renamed.

`packaging/reused-downloads.json` explicitly pins already-correct published installers. The metadata-only 1.1.2 release reused Linux **1.1.1**, checksum `f905c951c2024f1470d3a1ff34c36cd645ea1aea9589fc51c245c47a83ff02ea`, without rebuilding it. Mac and Windows received fresh **1.1.2** builds. The 1.1.3 logo build never published because a Mac runner could not be acquired. Release **1.1.4** ships the fruit logo, rounded desktop layout, and browser batch conversion, with fresh builds for all three platforms; the reuse list is now empty. Remove the Linux reuse record when shipping a functional Linux change; the same workflow will then build and verify a new DEB from the canonical version. Each manifest record has its own installed version, allowing platforms to release independently.

## Verification and publication

1. Build using the existing release workflow or the local packaging helpers. Verify the actual ZIP's plist/Mach-O or PE resource/sidecar, or the DEB's control fields. The runners additionally check Mac code signatures and conversion, Windows extracted version properties and GUI startup, and Linux installed metadata, ELF architecture, conversion and GUI startup on Ubuntu 22.04 and 24.04 (Mint 21/22 bases).
2. Publish the final assets. A reused DEB is copied byte-for-byte into the release so existing `releases/latest/download/` links continue to work. Existing release assets are never clobbered; a rerun with changed installer bytes fails.
3. Hash the final files and generate `sweet-suite-release.json` with the shared schema, actual versions, architecture, extension, immutable public HTTPS URLs, and full SHA-256 values. Re-download and hash every public URL before publishing the manifest. A reused Linux record retains its original versioned URL.
4. Commit only the verified manifest to `site/` on main and dispatch the existing Pages deployment. An older release cannot replace newer platform metadata or change a previously recorded version's checksum.

A build or URL verification failure prevents manifest publication. Existing downloads and manifest remain intact. Source regression tests also cover metadata generation, schema validation, identity, architecture, reuse, anti-downgrade and installer immutability safeguards.

## Promote a completed verified build

If a duplicate rebuild is delayed, `Publish Verified Release` can promote a completed `Build Release Assets` run using its `build_run_id`. The promotion checks all platform verification results and proves the build's Git source tree exactly matches the immutable current version tag. It then rechecks the downloaded packages and uses the same immutable-asset publisher, public-byte checksum verification, manifest validator, and Pages workflow. Unsuccessful builds or different source trees are rejected. This promotes tested files without rebuilding them.

If publication fails after assets are uploaded, retry only publication with the retained verified artifacts. Rebuilding an already-published version may produce different ZIP/PE bytes and is intentionally rejected.

## Fruit logo assets

The approved 16-bit fruit yin-yang PNG is kept at `site/assets/caption_converter_fruit_logo.png`. Run `python scripts/generate_icons.py` with Pillow installed to regenerate native ICNS/ICO, Linux hicolor PNGs, the bundled Tk window icon, and browser icons. Exports use nearest-neighbor scaling to retain pixel edges. Generated files and their source/file hashes are committed, so package builders do not regenerate icons. Pillow and CustomTkinter are runtime GUI dependencies installed by the normal packaging helpers.

Package verification checks the actual Mac bundle icon bytes and selection, the Windows executable's embedded RT_ICON images, and the DEB's hicolor icons, runtime icon, and desktop entry. The browser declares its ICO, 32px favicon, and Apple touch icon explicitly. Existing package IDs and the Sweet Suite app ID are unchanged.
