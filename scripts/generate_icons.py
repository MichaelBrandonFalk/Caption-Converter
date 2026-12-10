"""Export native icon formats from the approved PNG without changing its design.

Developer-only dependency: Pillow. Nearest-neighbor scaling keeps pixel edges.
Generated files are committed, so app builders do not need Pillow.
"""
from pathlib import Path
import hashlib
import io
import json
import struct
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'site/assets/caption_converter_fruit_logo.png'
OUT = ROOT / 'packaging/icons'


def main():
    original = Image.open(SOURCE).convert('RGBA')
    if original.width != original.height:
        raise ValueError('Approved icon must be square')
    OUT.mkdir(exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 180, 192, 256, 512, 1024]
    images = {n: original.resize((n, n), Image.Resampling.NEAREST) for n in sizes}
    for size, image in images.items():
        image.save(OUT / f'app_icon_{size}.png')
    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    images[256].save(OUT / 'app_icon.ico', format='ICO',
        sizes=[(n, n) for n in ico_sizes], append_images=[images[n] for n in ico_sizes])
    # PNG-backed ICNS entries, including retina variants, all use the same pixels.
    blocks = []
    for kind, size in [('icp4', 16), ('icp5', 32), ('icp6', 64), ('ic07', 128),
                       ('ic08', 256), ('ic09', 512), ('ic10', 1024),
                       ('ic11', 32), ('ic12', 64), ('ic13', 256), ('ic14', 512)]:
        buffer = io.BytesIO(); images[size].save(buffer, format='PNG')
        data = buffer.getvalue()
        blocks.append(kind.encode() + struct.pack('>I', len(data) + 8) + data)
    data = b''.join(blocks)
    (OUT / 'app_icon.icns').write_bytes(b'icns' + struct.pack('>I', len(data) + 8) + data)
    (ROOT / 'src/caption_converter/resources/app_icon.png').write_bytes((OUT / 'app_icon_256.png').read_bytes())
    for size in [32, 180, 192]:
        (ROOT / f'site/assets/app_icon_{size}.png').write_bytes((OUT / f'app_icon_{size}.png').read_bytes())
    (ROOT / 'site/assets/favicon.ico').write_bytes((OUT / 'app_icon.ico').read_bytes())
    files = sorted([*OUT.glob('*.png'), *OUT.glob('*.ico'), *OUT.glob('*.icns')])
    manifest = {'sourceSha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                'files': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (OUT / 'icon_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
