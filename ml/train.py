"""Offline PyTorch training script for ChestLens Lab.

Uses patient-level splitting to prevent data leakage and shares the exact
preprocessing module (`backend/app/ml/preprocess.py`) used at inference time.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from PIL import Image
from sklearn.model_selection import GroupShuffleSplit
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.ml.preprocess import get_eval_transform, get_train_transform  # noqa: E402

LABEL_MAP = {"NORMAL": 0, "PNEUMONIA": 1}


class ChestXrayDataset(Dataset):
    def __init__(self, rows: list[dict], data_dir: Path, transform) -> None:
        self.rows = rows
        self.data_dir = data_dir
        self.transform = transform

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int):
        row = self.rows[idx]
        img_path = Path(row["image_path"])
        if not img_path.is_absolute():
            img_path = self.data_dir / img_path
        with Image.open(img_path) as img:
            tensor = self.transform(img.convert("RGB"))
        label = torch.tensor(LABEL_MAP[row["label"].strip().upper()], dtype=torch.float32)
        return tensor, label


def load_manifest(manifest_path: Path) -> list[dict]:
    with manifest_path.open("r", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("Manifest CSV is empty.")
    required = {"image_path", "label", "patient_id"}
    if not required.issubset(rows[0].keys()):
        raise ValueError(f"Manifest must contain columns: {sorted(required)}")
    return rows


def patient_level_split(rows: list[dict], val_size: float = 0.15, test_size: float = 0.15, seed: int = 42):
    """Split rows strictly by patient_id so no patient appears in >1 split."""
    groups = [r["patient_id"] for r in rows]
    gss_test = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    trainval_idx, test_idx = next(gss_test.split(rows, groups=groups))

    trainval_rows = [rows[i] for i in trainval_idx]
    test_rows = [rows[i] for i in test_idx]

    relative_val = val_size / (1.0 - test_size)
    tv_groups = [r["patient_id"] for r in trainval_rows]
    gss_val = GroupShuffleSplit(n_splits=1, test_size=relative_val, random_state=seed)
    train_idx, val_idx = next(gss_val.split(trainval_rows, groups=tv_groups))

    train_rows = [trainval_rows[i] for i in train_idx]
    val_rows = [trainval_rows[i] for i in val_idx]

    # Assert zero patient leakage
    train_p = {r["patient_id"] for r in train_rows}
    val_p = {r["patient_id"] for r in val_rows}
    test_p = {r["patient_id"] for r in test_rows}
    assert train_p.isdisjoint(val_p) and train_p.isdisjoint(test_p) and val_p.isdisjoint(test_p)
    return train_rows, val_rows, test_rows


def build_model(architecture: str, pretrained: bool) -> nn.Module:
    if architecture == "resnet18":
        weights = models.ResNet18_Weights.DEFAULT if pretrained else None
        net = models.resnet18(weights=weights)
        net.fc = nn.Linear(net.fc.in_features, 1)
        return net
    if architecture == "densenet121":
        weights = models.DenseNet121_Weights.DEFAULT if pretrained else None
        net = models.densenet121(weights=weights)
        net.classifier = nn.Linear(net.classifier.in_features, 1)
        return net
    raise ValueError(f"Unsupported architecture: {architecture}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Train ChestLens Lab pneumonia classifier")
    parser.add_argument("--manifest", type=Path, required=True, help="CSV with image_path,label,patient_id")
    parser.add_argument("--data-dir", type=Path, default=Path("."), help="Base directory for relative image paths")
    parser.add_argument("--output-dir", type=Path, default=Path("./artifacts"), help="Where to save checkpoint & splits")
    parser.add_argument("--architecture", choices=["resnet18", "densenet121"], default="resnet18")
    parser.add_argument("--model-version", type=str, default="chestlens-resnet18-v1")
    parser.add_argument("--epochs", type=int, default=10)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--pretrained", action="store_true", help="Initialize from ImageNet weights")
    parser.add_argument("--freeze-backbone", action="store_true", help="Freeze early layers for faster CPU fine-tuning")
    parser.add_argument("--max-samples", type=int, default=0, help="Optional cap on total manifest rows (0 = use all)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    torch.manual_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    rows = load_manifest(args.manifest)
    if args.max_samples > 0 and len(rows) > args.max_samples:
        import random
        rng = random.Random(args.seed)
        rows = rng.sample(rows, args.max_samples)
    train_rows, val_rows, test_rows = patient_level_split(rows, seed=args.seed)

    # Save held-out test split for evaluate.py
    test_manifest = args.output_dir / "test_split.json"
    test_manifest.write_text(json.dumps(test_rows, indent=2), encoding="utf-8")

    train_ds = ChestXrayDataset(train_rows, args.data_dir, get_train_transform())
    val_ds = ChestXrayDataset(val_rows, args.data_dir, get_eval_transform())
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)

    net = build_model(args.architecture, args.pretrained).to(device)
    if args.freeze_backbone:
        for name, param in net.named_parameters():
            if not (name.startswith("layer4") or name.startswith("fc") or name.startswith("classifier")):
                param.requires_grad = False
    criterion = nn.BCEWithLogitsLoss()
    optimizer = torch.optim.AdamW(filter(lambda p: p.requires_grad, net.parameters()), lr=args.lr, weight_decay=1e-4)

    best_val_loss = float("inf")
    ckpt_path = args.output_dir / f"{args.model_version}.pt"

    for epoch in range(1, args.epochs + 1):
        net.train()
        train_loss = 0.0
        for x, y in train_loader:
            x, y = x.to(device), y.to(device).unsqueeze(1)
            optimizer.zero_grad()
            loss = criterion(net(x), y)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * x.size(0)
        train_loss /= max(1, len(train_ds))

        net.eval()
        val_loss = 0.0
        with torch.no_grad():
            for x, y in val_loader:
                x, y = x.to(device), y.to(device).unsqueeze(1)
                val_loss += criterion(net(x), y).item() * x.size(0)
        val_loss /= max(1, len(val_ds))

        print(f"Epoch {epoch}/{args.epochs} | train_loss={train_loss:.4f} | val_loss={val_loss:.4f}", flush=True)
        if val_loss < best_val_loss:
            best_val_loss = val_loss
            torch.save(
                {
                    "architecture": args.architecture,
                    "model_version": args.model_version,
                    "class_mapping": LABEL_MAP,
                    "state_dict": net.state_dict(),
                },
                ckpt_path,
            )

    print(f"Saved best checkpoint to {ckpt_path}")
    print(f"Held-out test split saved to {test_manifest}")


if __name__ == "__main__":
    main()
