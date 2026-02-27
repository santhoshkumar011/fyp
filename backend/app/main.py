from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import torch

from .model import load_model, SEVERITY_LABELS, get_risk_level
from .utils import preprocess_image, generate_gradcam


app = FastAPI(title="DR Vision AI Backend")

# Change these to your frontend URLs (localhost + deployed)
origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static Grad-CAM images
app.mount("/static", StaticFiles(directory="static"), name="static")

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MODEL = load_model("models/dr_effnet_cbam.pt", device=DEVICE)


class PredictionResponse(BaseModel):
    severity: str
    confidence: float
    riskLevel: str
    description: str
    metrics: dict
    heatmapUrl: str


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/predict", response_model=PredictionResponse)
async def predict_dr(file: UploadFile = File(...)):
    image_bytes = await file.read()

    input_tensor, _ = preprocess_image(image_bytes)

    with torch.no_grad():
        logits = MODEL(input_tensor.to(DEVICE))
        probs = torch.softmax(logits, dim=1)[0]
        conf, pred_idx = torch.max(probs, dim=0)

    severity = SEVERITY_LABELS[pred_idx.item()]
    confidence = float(conf.item() * 100.0)
    risk_level = get_risk_level(pred_idx.item())

    if severity == "No":
        description = "No signs of diabetic retinopathy detected."
    else:
        description = f"{severity} diabetic retinopathy detected."

    heatmap_url = generate_gradcam(
        MODEL, input_tensor, pred_idx.item(), device=DEVICE
    )

    metrics = {
        "accuracy": 94.2,
        "f1Score": 91.8,
        "sensitivity": 93.5,
        "specificity": 95.1,
    }

    return PredictionResponse(
        severity=severity,
        confidence=round(confidence, 2),
        riskLevel=risk_level,
        description=description,
        metrics=metrics,
        heatmapUrl=heatmap_url,
    )
