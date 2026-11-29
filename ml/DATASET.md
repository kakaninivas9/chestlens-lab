# ChestLens Lab — Dataset & Modeling Documentation

## 1. Recommended Licensed Dataset
ChestLens Lab is designed to be trained on:
- **Chest X-Ray Images (Pneumonia) — Kermany et al., 2018**
  - Kaggle mirror: `https://www.kaggle.com/datasets/paultimothymooney/chest-xray-pneumonia`
  - License: **CC BY 4.0**
  - Contains posterior-anterior (PA) pediatric chest radiographs labeled as `NORMAL` or `PNEUMONIA`.
  - **Important**: The original Kaggle folder split (`train`/`val`/`test`) can contain multiple images from the same patient. To prevent data leakage, run `ml/prepare_kermany_manifest.py` to extract `patient_id` from each filename, and then `ml/train.py` performs **patient-level group splitting** (`GroupShuffleSplit`) so all images from a given patient appear in only one of `train`, `val`, or `test`.

### Quick Command for Kaggle Dataset
```bash
python ml/prepare_kermany_manifest.py --chest-xray-dir path/to/chest_xray --output ml/manifest.csv
python ml/train.py --manifest ml/manifest.csv --data-dir path/to/chest_xray --output-dir ml/artifacts --pretrained --epochs 10
python ml/evaluate.py --checkpoint ml/artifacts/chestlens-resnet18-v1.pt --test-split ml/artifacts/test_split.json --data-dir path/to/chest_xray
```

## 2. Manifest Format (`manifest.csv`)
Prepare a CSV file with the following columns:
```csv
image_path,label,patient_id
images/person1_bacteria_1.jpeg,PNEUMONIA,person1
images/NORMAL2-IM-1427-0001.jpeg,NORMAL,NORMAL2
```
- `image_path`: Path to the JPG/PNG image (relative to `--data-dir` or absolute).
- `label`: Either `NORMAL` (mapped to `0`) or `PNEUMONIA` (mapped to `1`).
- `patient_id`: Unique patient identifier used to guarantee zero patient overlap across train/val/test splits.

## 3. Class Mapping
| Label | Integer Target | Meaning |
|---|---|---|
| `NORMAL` | `0` | No pneumonia finding in dataset label |
| `PNEUMONIA` | `1` | Pneumonia finding in dataset label |

The model outputs a single logit, converted via `sigmoid(logit)` to `pneumonia_probability` in `[0, 1]`.

## 4. Shared Preprocessing
Both `ml/train.py`, `ml/evaluate.py`, and `backend/app/ml/model.py` import `backend/app/ml/preprocess.py`:
- Convert image to 3-channel `RGB`
- Resize to `224 x 224`
- Convert to float tensor in `[0, 1]`
- Normalize with ImageNet mean `(0.485, 0.456, 0.406)` and std `(0.229, 0.224, 0.225)`
- Training only: mild horizontal flip (`p=0.5`) and `±7°` rotation. Validation, evaluation, and inference use the deterministic `get_eval_transform()`.

## 5. Limitations & Intended Use
- **Not for clinical diagnosis**: Model probabilities reflect statistical patterns in the training dataset, not diagnostic certainty.
- **Dataset shift**: Models trained on pediatric PA radiographs (Kermany et al.) may not generalize to adult, portable AP, or differently acquired radiographs.
- **No bundled weights**: No model checkpoint is shipped in this repository. You must train or supply your own checkpoint and set `MODEL_CHECKPOINT_PATH`.
