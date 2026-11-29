from pathlib import Path
import torch
import torch.nn as nn
from torchvision import models
from app.config import get_settings
from app.ml.preprocess import preprocess_image_bytes


def build_classifier(architecture: str = "resnet18") -> nn.Module:
    """Build binary chest X-ray classifier (outputs 1 logit for PNEUMONIA)."""
    if architecture == "resnet18":
        net = models.resnet18(weights=None)
        net.fc = nn.Linear(net.fc.in_features, 1)
        return net
    if architecture == "densenet121":
        net = models.densenet121(weights=None)
        net.classifier = nn.Linear(net.classifier.in_features, 1)
        return net
    raise ValueError(f"Unsupported architecture: {architecture}")


class ModelService:
    """Loads a real PyTorch checkpoint when configured; refuses to fake scores."""

    def __init__(self) -> None:
        self.configured: bool = False
        self.model: nn.Module | None = None
        self.architecture: str | None = None
        self.model_version: str = "unconfigured"
        self.device = torch.device("cpu")
        self.load_from_settings()

    def load_from_settings(self) -> None:
        settings = get_settings()
        ckpt_path = settings.model_checkpoint_path.strip()
        self.configured = False
        self.model = None
        self.architecture = None
        self.model_version = "unconfigured"

        if not ckpt_path:
            return

        path = Path(ckpt_path)
        if not path.is_file():
            return

        checkpoint = torch.load(path, map_location=self.device, weights_only=True)
        arch = checkpoint.get("architecture", "resnet18")
        version = checkpoint.get("model_version", settings.model_version or path.stem)
        state_dict = checkpoint.get("state_dict", checkpoint)

        net = build_classifier(arch)
        net.load_state_dict(state_dict)
        net.to(self.device)
        net.eval()

        self.model = net
        self.architecture = arch
        self.model_version = str(version)
        self.configured = True

    def predict_probability(self, image_bytes: bytes) -> float:
        if not self.configured or self.model is None:
            raise RuntimeError("Model not configured")
        tensor = preprocess_image_bytes(image_bytes).to(self.device)
        with torch.no_grad():
            logit = self.model(tensor).squeeze()
            prob = torch.sigmoid(logit).item()
        return float(max(0.0, min(1.0, prob)))


model_service = ModelService()
