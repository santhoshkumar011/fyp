# app/utils.py
import io
import os
import uuid
from typing import Tuple

import cv2
import numpy as np
from PIL import Image
import torch
from torchvision import transforms

# CLAHE-based preprocessing
def preprocess_image(image_bytes: bytes) -> Tuple[torch.Tensor, np.ndarray]:
    # load with PIL then convert to OpenCV format
    pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    np_img = np.array(pil_img)

    # Convert to LAB and apply CLAHE on L-channel
    lab = cv2.cvtColor(np_img, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    cl = clahe.apply(l)
    limg = cv2.merge((cl, a, b))
    enhanced = cv2.cvtColor(limg, cv2.COLOR_LAB2RGB)

    # resize to EfficientNet-B3 input size (300x300)
    resized = cv2.resize(enhanced, (300, 300))

    # normalize
    transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485, 0.456, 0.406],   # ImageNet mean
            std=[0.229, 0.224, 0.225]     # ImageNet std
        )
    ])

    tensor = transform(resized).unsqueeze(0)  # shape: (1, 3, 300, 300)
    return tensor, resized


# Very simple Grad-CAM implementation for last conv feature map
def generate_gradcam(model, input_tensor, target_class, device="cpu", save_dir="static/gradcam") -> str:
    model.eval()
    input_tensor = input_tensor.to(device)

    conv_features = []
    gradients = []

    # Hook the last conv layer
    def forward_hook(module, inp, out):
        conv_features.append(out)

    def backward_hook(module, grad_in, grad_out):
        gradients.append(grad_out[0])

    # Assuming last features block is model.backbone.features
    last_conv = model.backbone.features[-1]
    fh = last_conv.register_forward_hook(forward_hook)
    bh = last_conv.register_backward_hook(backward_hook)

    # Forward
    outputs = model(input_tensor)
    score = outputs[0, target_class]

    # Backward
    model.zero_grad()
    score.backward()

    # Remove hooks
    fh.remove()
    bh.remove()

    # Get features and gradients
    fmap = conv_features[0]          # (1, C, H, W)
    grads = gradients[0]             # (1, C, H, W)

    weights = grads.mean(dim=(2, 3), keepdim=True)  # (1, C, 1, 1)
    cam = (weights * fmap).sum(dim=1, keepdim=True) # (1, 1, H, W)
    cam = cam.relu()
    cam = cam[0, 0].detach().cpu().numpy()

    cam -= cam.min()
    cam /= (cam.max() + 1e-8)
    cam = cv2.resize(cam, (300, 300))

    # convert to heatmap
    heatmap = (cam * 255).astype(np.uint8)
    heatmap = cv2.applyColorMap(heatmap, cv2.COLORMAP_JET)
    heatmap = cv2.cvtColor(heatmap, cv2.COLOR_BGR2RGB)

    # overlay on original image (which we re-build from tensor)
    orig = input_tensor[0].detach().cpu().numpy()
    orig = np.transpose(orig, (1, 2, 0))  # HWC
    orig = orig * np.array([0.229, 0.224, 0.225]) + np.array([0.485, 0.456, 0.406])
    orig = np.clip(orig, 0, 1)
    orig = (orig * 255).astype(np.uint8)

    overlay = (0.4 * heatmap + 0.6 * orig).astype(np.uint8)

    os.makedirs(save_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.png"
    path = os.path.join(save_dir, filename)
    Image.fromarray(overlay).save(path)

    return f"/static/gradcam/{filename}"
