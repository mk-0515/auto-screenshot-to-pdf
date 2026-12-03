import json
import sys
from pathlib import Path
from datetime import datetime

import img2pdf
from PIL import Image

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"

SCREEN_DIR = Path.home() / "Pictures" / "Screenshots"

config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
DEST_ROOT = Path(config["save_dir"])
PDF_NAME = config["pdf_name"].strip()

DEST_ROOT.mkdir(parents=True, exist_ok=True)

if len(sys.argv) < 2:
    print("start_time (yyyymmddHHMMSS) is required")
    sys.exit(1)

start_str = sys.argv[1]
start_time = datetime.strptime(start_str, "%Y%m%d%H%M%S")


def make_unique_pdf_path(dest_root: Path, base_name: str) -> Path:
    pdf_path = dest_root / f"{base_name}.pdf"
    if not pdf_path.exists():
        return pdf_path

    i = 1
    while True:
        candidate = dest_root / f"{base_name}({i}).pdf"
        if not candidate.exists():
            return candidate
        i += 1


targets = []
for path in SCREEN_DIR.glob("Screenshot_*.png"):
    try:
        stamp = path.stem.replace("Screenshot_", "")
        shot_time = datetime.strptime(stamp, "%Y%m%d%H%M%S")
        if shot_time >= start_time:
            targets.append((shot_time, path))
    except Exception:
        continue

targets.sort(key=lambda x: x[0])

if not targets:
    print("No screenshots found")
    sys.exit(0)

temp_dir = DEST_ROOT / "_temp_pdf_images"
temp_dir.mkdir(exist_ok=True)

converted_paths = []
original_paths = []

for i, (_, src_path) in enumerate(targets, start=1):
    with Image.open(src_path) as img:
        rgb_img = Image.new("RGB", img.size, (255, 255, 255))
        if "A" in img.getbands():
            rgb_img.paste(img, mask=img.getchannel("A"))
        else:
            rgb_img.paste(img.convert("RGB"))

        dst_path = temp_dir / f"{i:04d}.png"
        rgb_img.save(dst_path, "PNG")
        converted_paths.append(str(dst_path))
        original_paths.append(src_path)

pdf_path = make_unique_pdf_path(DEST_ROOT, PDF_NAME)

with open(pdf_path, "wb") as f:
    f.write(img2pdf.convert(converted_paths))

print(f"PDF created: {pdf_path}")

for original_path in original_paths:
    try:
        original_path.unlink()
    except Exception:
        pass

for temp_path in temp_dir.glob("*"):
    try:
        temp_path.unlink()
    except Exception:
        pass

try:
    temp_dir.rmdir()
except Exception:
    pass

print("Deleted screenshots and temp folder")