#!/usr/bin/env python3
"""Build a reproducible language pack from text and speech resources."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

SPEECH = re.compile(r'module/sound/speech/(?:[0-9]{5}/v[0-9]+_[mf]|slide/(?:v[0-9]+_[mf]|10second|deathsound))\.mp3')


def speech_header(data):
    offset = 0
    if data.startswith(b'ID3'):
        if len(data) < 10 or max(data[6:10]) >= 128:
            return False
        offset = 10 + sum(n << (7 * i) for i, n in enumerate(reversed(data[6:10])))
    header = data[offset:offset+4]
    return (len(header) == 4 and header[0] == 255 and header[1] & 0xe6 == 0xe2
            and header[1] & 0x18 != 8 and header[2] & 0xf0 != 0xf0 and header[2] & 12 != 12)

FORMAT = re.compile(r"%[-+ #0'123456789.*$hljztL]*[diuoxXfFeEgGaAcspn%]")
TOKEN = re.compile(r"@[sktpid]\d+@")
# Embedded by tools/generate-aid.py so copied build.py remains standalone.
AID_LITERAL_KEYS = frozenset((
    "(@i55@:+20%, OtherRes:-50%) @s4@:(+1) MC:80",
    "@i43@:1-12 @i44@:3-9 (5% Chance of Fear) @i46@:20 @i28@:10 MC:20",
    "@i43@:1-4(+2) @i44@:1-2 @s12@(-95%) maxFT(-50%) MC:40 @i28@ (free/occupied off hand):3/3",
    "@i43@:1-8 @i44@:3-12 @s0@:@s2@:(+1) @s12@:(+50%) @p62@ @i28@:5 MC:40",
    "@i43@:5-15 @i44@:1-9 @i54@:(-100%) Random @p33@ ROM:BoL only targets allies @i28@ (free/occupied off hand):8/10 MC:75 [Chop]",
    "@i50@:11 @i51@:20 AR:(+20%) @s0@:@s1@:@s5@:(-3) @k1@:(-3/20) @i56@:-25 MC:25",
    "@i50@:11(+20) @i51@:16 AR:(+30) @i51@(+20%)@i52@:@i55@(-100%) @i56@:-25 MC:100",
    "@i50@:12 @i51@:23 @i53@:5 @i51@:(+20%) @i52@:(-100%) DOT:@i44@,@i47@ @i54@:-10 @i56@:-25 MC:60 cannot be resisted",
    "@i50@:15 @i51@:36 @i53@:30 @i51@(+%20) DOT:@i44@ crit:Self-FTdmg @i54@:-10 @i56@:-80 MC:50",
    "@i50@:15 @i51@:5 @s5@:-1 @i51@:(+20%) Crit:@p51@ Visual Effect MC:80",
    "@i50@:20(5) @i51@:15(7) @i53@:10(10) @i54@:-20 @s12@:(+%40) @i56@:-80 MC:40",
    "@i50@:3 @i51@:2 (@i52@:-100%, OtherRes:+20%) DOT:@i44@,@i47@ @i53@:-15 @i55@:(10) MC:50",
    "@i50@:30 AR(+20%) @s0@:@s1@:@s6@(-3) MaxFT(-95%) MC:20",
    "@i50@:7 @i51@:20 (@i52@:-100%, OtherRes:+20%) DOT:@i44@,@i47@ @i53@:2 @i54@:-20 @i56@:-90 MC:50 cannot be resisted",
    "@i50@:9 @i51@:14 @i53@:5 @i51@:(-50%) @i55@(+20%) @i56@:-10 MC:25",
    "@i50@:9 @i51@:16 @i53@:5 @i51@:(+20%) @i52@:(-100%) DOT:@i44@,@i47@ @i56@:-10 MC:10 cannot be resisted",
    "@i51@:(-50%) @i55@:(+20%) MC:80",
    "@i51@:5 @i43@:+3 AR:(+100%) @i52@(-200%) DOT:@i44@,@i47@ MC:30 ROCH:Self-@i47@:1-10",
    "@i51@:@i55@:(-50%) @s5@:(+4) @k0@:(+2/20) maxHP:@i44@(-20%) @i50@:10 @i51@:5 MC:50",
    "@s0@:(+1) @s2@:(+1) @s12@:(+50%)",
    "Bonus to picklock skill +10%",
    "Bonus to picklock skill +5% [Crafting]",
    "Casts any random spell:30% chance you will be the target",
    "Invisibility on wear, @s12@:(-100%) DOT:HP,@i44@ MC:75",
))
SUBTITLES = re.compile(r'module/(?:movies/[a-z0-9_]+|sound/speech/slide/v[0-9]+_[mf])(?:\.[0-9])?\.srt')
LOCALE = re.compile(r"[a-z]{2,3}(?:-[a-z]{2,8})*")


def check_catalogue(raw):
    keys = set()
    if len(raw) > 1024 * 1024 or raw.startswith(b'\xef\xbb\xbf'):
        raise ValueError('Use UTF-8 without a BOM, up to 1 MiB')
    for n, line in enumerate(raw.decode('utf-8').split('\n'), 1):
        line = line.removesuffix('\r')
        if not line or line.startswith('#'):
            continue
        key, value = line.split('\t')
        if (not key or not value or key in keys or key.count('%') != value.count('%')
                or (key not in AID_LITERAL_KEYS and FORMAT.findall(key) != FORMAT.findall(value))
                or TOKEN.findall(key) != TOKEN.findall(value)
                or (key in AID_LITERAL_KEYS and '@' in TOKEN.sub('', value))
                or (key not in AID_LITERAL_KEYS and any(f.endswith('n') for f in FORMAT.findall(value)))):
            raise ValueError(f'Invalid or repeated translation on line {n}')
        keys.add(key)
    if not 0 < len(keys) <= 4096:
        raise ValueError('Expected 1 to 4096 entries')
    return len(keys)


def build(root, destination):
    meta = json.loads((root / 'pack.json').read_text(encoding='utf-8'))
    locale = meta['locale']
    if meta['format'] != 1 or not LOCALE.fullmatch(locale) or len(locale) > 15:
        raise ValueError('Unsupported pack format or locale')
    for key in ('version', 'minimum', 'maximum'):
        if not re.fullmatch(r'(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}', meta[key]):
            raise ValueError(key)
    files = {}
    seen = set()
    speech_size = text_size = 0
    for path in sorted(root.rglob('*'), key=lambda p: p.as_posix()):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise ValueError(name)
        if path.is_dir() or name == 'pack.json':
            continue
        voice = SPEECH.fullmatch(name)
        subtitles = SUBTITLES.fullmatch(name)
        if name.lower() in seen or '..' in name or len(name) > 170 or not voice and not subtitles and not re.fullmatch(
                r"interface\.tsv|(?:global|module)/(?:[a-z0-9_][a-z0-9 _'.-]*/)+[a-z0-9_][a-z0-9 _'.-]*\.(?:mes|dlg)|notices/[a-zA-Z0-9_-]+\.(?:txt|rtf)", name):
            raise ValueError(name)
        seen.add(name.lower())
        data = path.read_bytes()
        if not data or len(data) > 8 * 1024 * 1024:
            raise ValueError(name)
        if voice:
            if meta.get('modules') != ['Arcanum'] or not speech_header(data):
                raise ValueError(name)
            speech_size += len(data)
            if speech_size > 256 << 20:
                raise ValueError('Speech exceeds 256 MiB')
            files[name] = data
            continue
        text_size += len(data)
        if not name.startswith('notices/') and b'\0' in data:
            raise ValueError(name)
        if name == 'interface.tsv':
            print(check_catalogue(data), 'translated interface strings')
        elif subtitles:
            if meta.get('modules') != ['Arcanum']:
                raise ValueError(name)
            # SubRip files are UTF-8 NFC whatever the resource encoding.
            for number, line in enumerate(data.decode('utf-8').splitlines(), 1):
                if unicodedata.normalize('NFC', line) != line:
                    raise ValueError(f'{name}: line {number} is not NFC')
        elif meta['encoding'] == 'utf-8' and not name.startswith('notices/'):
            data.decode('utf-8')
        files[name] = data
    if not any(not n.startswith('notices/') for n in files):
        raise ValueError('Missing translations')
    meta['files'] = {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    files['pack.json'] = json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2).encode() + b'\n'
    if len(files) > 4097 or len(files['pack.json']) > 1 << 20 or text_size + len(files['pack.json']) > 64 << 20:
        raise ValueError('Pack exceeds launcher limits')
    destination.mkdir(parents=True, exist_ok=True)
    asset = destination / f"arcanum-{locale}-{meta['version']}.zip"
    with ZipFile(asset, 'w') as archive:
        for name, data in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            if SPEECH.fullmatch(name):
                archive.writestr(info, data, compress_type=ZIP_STORED)
            else:
                archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    if asset.stat().st_size > 320 << 20:
        raise ValueError('ZIP exceeds 320 MiB')
    checksum = hashlib.sha256()
    with asset.open('rb') as stream:
        while chunk := stream.read(1024 * 1024):
            checksum.update(chunk)
    digest = checksum.hexdigest()
    (destination / 'SHA256SUMS.txt').write_bytes(f'{digest}  {asset.name}\n'.encode())
    print(asset, len(files), digest)
    return asset


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path, default=Path('pack'))
    parser.add_argument('--output', type=Path, default=Path('dist'))
    args = parser.parse_args()
    build(args.source, args.output)
