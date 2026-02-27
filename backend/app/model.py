import os
import torch
import torch.nn as nn
from torchvision.models import efficientnet_b3, EfficientNet_B3_Weights

NUM_CLASSES = 5  # No, Mild, Moderate, Severe, Proliferative

SEVERITY_LABELS = ["No", "Mild", "Moderate", "Severe", "Proliferative"]


def get_risk_level(severity_idx: int) -> str:
    """
    Map class index to risk level label for frontend.
    """
    if severity_idx == 0:
        return "none"
    if severity_idx == 1:
        return "mild"
    if severity_idx == 2:
        return "moderate"
    return "severe"


class DREfficientNetCBAM(nn.Module):
    """
    DR classifier using EfficientNet-B3 backbone.
    (You can extend this and inject CBAM modules in features[] blocks
    exactly as you did in your training code.)
    """

    def __init__(self, num_classes: int = NUM_CLASSES):
        super().__init__()
        self.backbone = efficientnet_b3(
            weights=EfficientNet_B3_Weights.IMAGENET1K_V1
        )
        in_features = self.backbone.classifier[1].in_features

        self.backbone.classifier[1] = nn.Linear(in_features, num_classes)

        # TODO: Insert CBAM blocks here if you used them in training

    def forward(self, x):
        return self.backbone(x)


def load_model(weights_path: str = "models/dr_effnet_cbam.pt", device: str = "cpu"):
    """
    Load model with weights if available.
    If file missing/corrupt, use only ImageNet-pretrained backbone (for demo).
    """
    model = DREfficientNetCBAM(num_classes=NUM_CLASSES)
    model.to(device)

    if os.path.exists(weights_path) and os.path.getsize(weights_path) > 0:
        try:
            print(f"[MODEL] Loading weights from: {weights_path}")
            state = torch.load(weights_path, map_location=device)
            model.load_state_dict(state)
            print("[MODEL] Custom DR weights loaded ✅")
        except Exception as e:
            print(f"[MODEL] Failed to load weights ({e}). Using ImageNet weights only ⚠️")
    else:
        print("[MODEL] Weights file missing or empty. Using ImageNet weights only ⚠️")

    model.eval()
    return model
