"""Shared image preprocessing for both PyTorch training and FastAPI inference.

Keeping this module single-sourced guarantees that inference uses the exact
same resize, color conversion, and normalization statistics as training.
"""

from io import BytesIO
from PIL import Image
import torch
from torchvision import transforms

IMAGE_SIZE = 224
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
CLASS_NAMES = ("NORMAL", "PNEUMONIA")


def get_eval_transform() -> transforms.Compose:
    """Deterministic transform used for validation, evaluation, and inference."""
    return transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])


def get_train_transform() -> transforms.Compose:
    """Training transform with mild, domain-appropriate augmentation."""
    return transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=7),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])


def preprocess_image_bytes(image_bytes: bytes) -> torch.Tensor:
    """Decode raw bytes into a normalized (1, 3, 224, 224) float32 tensor."""
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
        tensor = get_eval_transform()(rgb)
    return tensor.unsqueeze(0)
