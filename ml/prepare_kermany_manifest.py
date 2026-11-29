"""Build a patient-level manifest.csv from the Kaggle Kermany Chest X-Ray dataset.

Dataset URL: https://www.kaggle.com/datasets/paultimothymooney/chest-xray-pneumonia
License: CC BY 4.0 (Kermany et al., 2018)

The Kaggle archive organizes images under:
  chest_xray/{train,val,test}/{NORMAL,PNEUMONIA}/*.jpeg

Because the original folder split can contain multiple images from the same
patient, this script extracts a patient_id from each filename so `train.py`
can perform strict patient-level splitting with zero leakage.
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

PNEUMONIA_RE = re.compile(r"^(person\d+)_", re.IGNORECASE)
NORMAL_RE = re.compile(r"^((?:NORMAL2-)?IM-\d+)", re.IGNORECASE)


def extract_patient_id(filename: str, label: str) -> str:
    stem = Path(filename).stem
    if label == "PNEUMONIA":
        m = PNEUMONIA_RE.match(stem)
        if m:
            return f"p_{m.group(1).lower()}"
    else:
        m = NORMAL_RE.match(stem)
        if m:
            return f"n_{m.group(1).lower()}"
    # Fallback: use stem prefix before last dash/underscore
    return f"{label[0].lower()}_{stem}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Create manifest.csv from Kaggle chest_xray directory")
    parser.add_argument("--chest-xray-dir", type=Path, required=True, help="Path to extracted chest_xray folder")
    parser.add_argument("--output", type=Path, default=Path("ml/manifest.csv"), help="Output manifest CSV path")
    args = parser.parse_args()

    root = args.chest_xray_dir.resolve()
    if not root.is_dir():
        raise SystemExit(f"Directory not found: {root}")

    rows: list[tuple[str, str, str]] = []
    seen_paths: set[str] = set()

    for split in ("train", "val", "test"):
        for label in ("NORMAL", "PNEUMONIA"):
            folder = root / split / label
            if not folder.is_dir():
                continue
            for img_path in sorted(folder.iterdir()):
                if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                    continue
                rel = img_path.relative_to(root).as_posix()
                if rel in seen_paths:
                    continue
                seen_paths.add(rel)
                patient_id = extract_patient_id(img_path.name, label)
                rows.append((rel, label, patient_id))

    if not rows:
        raise SystemExit(f"No JPG/PNG images found under {root}/{{train,val,test}}/{{NORMAL,PNEUMONIA}}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["image_path", "label", "patient_id"])
        writer.writerows(rows)

    unique_patients = len({r[2] for r in rows})
    print(f"Wrote {len(rows)} images ({unique_patients} unique patient IDs) to {args.output}")


if __name__ == "__main__":
    main()
