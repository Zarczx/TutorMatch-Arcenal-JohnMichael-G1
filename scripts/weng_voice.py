"""List Weng's tour lines and the voice clip each one plays.

Each line in static/js/weng.js plays static/audio/weng/<id>.mp3, where <id> is the
FNV-1a hash of the text (the same voiceId() as in weng.js). Run this after editing a
line to see which clips need recording again:

    python scripts/weng_voice.py            # missing clips only
    python scripts/weng_voice.py --all      # every line
    python scripts/weng_voice.py --json     # id and text for every line, as JSON
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "static" / "js" / "weng.js"
AUDIO = ROOT / "static" / "audio" / "weng"


def voice_id(text):
    h = 0x811C9DC5
    for ch in text:
        h ^= ord(ch)
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def lines():
    seen = []
    for m in re.finditer(r"text: '((?:[^'\\]|\\.)*)'", JS.read_text(encoding="utf-8")):
        text = m.group(1).replace("\\'", "'")
        if text not in seen:
            seen.append(text)
    return [(voice_id(t), t) for t in seen]


def main(argv):
    rows = lines()
    if "--json" in argv:
        print(json.dumps([{"id": i, "text": t} for i, t in rows], ensure_ascii=False, indent=1))
        return 0
    missing = [(i, t) for i, t in rows if not (AUDIO / f"{i}.mp3").exists()]
    for i, t in rows if "--all" in argv else missing:
        print(f"{i}  {t}")
    print(f"{len(rows) - len(missing)} of {len(rows)} lines have a clip.", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
