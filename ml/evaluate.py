"""Evaluate a trained ChestLens Lab checkpoint on held-out patient-split test data.

Reports Precision, Recall, F1, ROC-AUC, and the Confusion Matrix.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sklearn.metrics import (
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
import torch
from torch.utils.data import DataLoader

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))
sys.path.insert(0, str(REPO_ROOT / "ml"))

from app.ml.model import build_classifier  # noqa: E402
from app.ml.preprocess import get_eval_transform  # noqa: E402
from train import ChestXrayDataset  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ChestLens Lab checkpoint on held-out test set")
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--test-split", type=Path, required=True, help="JSON test split produced by train.py")
    parser.add_argument("--data-dir", type=Path, default=Path("."))
    parser.add_argument("--threshold", type=float, default=0.5)
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    ckpt = torch.load(args.checkpoint, map_location=device, weights_only=True)
    net = build_classifier(ckpt["architecture"]).to(device)
    net.load_state_dict(ckpt["state_dict"])
    net.eval()

    test_rows = json.loads(args.test_split.read_text(encoding="utf-8"))
    ds = ChestXrayDataset(test_rows, args.data_dir, get_eval_transform())
    loader = DataLoader(ds, batch_size=args.batch_size, shuffle=False)

    y_true: list[int] = []
    y_prob: list[float] = []

    with torch.no_grad():
        for x, y in loader:
            probs = torch.sigmoid(net(x.to(device)).squeeze(1)).cpu().tolist()
            y_prob.extend(probs)
            y_true.extend([int(v) for v in y.tolist()])

    y_pred = [1 if p >= args.threshold else 0 for p in y_prob]

    precision = precision_score(y_true, y_pred, zero_division=0)
    recall = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    roc_auc = roc_auc_score(y_true, y_prob) if len(set(y_true)) > 1 else float("nan")
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])

    report = {
        "model_version": ckpt.get("model_version", "unknown"),
        "samples": len(y_true),
        "threshold": args.threshold,
        "precision": round(float(precision), 4),
        "recall": round(float(recall), 4),
        "f1": round(float(f1), 4),
        "roc_auc": round(float(roc_auc), 4) if roc_auc == roc_auc else None,
        "confusion_matrix": {
            "labels": ["NORMAL (0)", "PNEUMONIA (1)"],
            "matrix": cm.tolist(),
        },
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
