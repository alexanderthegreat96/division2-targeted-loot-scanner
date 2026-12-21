"""Phase B — train the loot-marker detector on a cloud GPU (Colab / Kaggle).

This is the ONLY learned component of the hybrid: it finds loot *markers*
(the pips) at any resolution/position — it never classifies loot, so new loot
never requires retraining.

How to run (Colab/Kaggle, GPU runtime):
    1. Upload dataset.zip (built locally by sidecar/ai_engine/build_dataset.py) and unzip it
       so you have ./dataset/data.yaml
    2. pip install ultralytics
    3. python train_detector.py          (or paste the body into a cell)
    4. Download runs/loot_marker/weights/best.onnx  -> that's what the sidecar runs.

Notes:
    * imgsz=1280 — the markers are small relative to a 4K frame; 640 loses the
      mission pips. Drop to 960 if the GPU is tight.
    * fliplr=0.0 — the map is directional; horizontal flips are unrealistic.
    * HSV + scale augmentation is what buys lighting/resolution robustness from a
      small real dataset. yolo11n is the nano model (fast, CPU-friendly at serve).
"""

from ultralytics import YOLO


def main():
    model = YOLO("yolo11n.pt")  # pretrained nano
    model.train(
        data="dataset/data.yaml",
        epochs=150,
        imgsz=1280,
        batch=8,
        patience=40,
        # augmentation: lighting + scale/translate; no flips (directional map)
        hsv_h=0.015, hsv_s=0.7, hsv_v=0.6,
        scale=0.5, translate=0.1, degrees=0.0, fliplr=0.0, mosaic=1.0,
        project="runs", name="loot_marker",
    )
    metrics = model.val()
    print("mAP50:", metrics.box.map50, " mAP50-95:", metrics.box.map)
    # export for CPU inference in the sidecar (onnxruntime)
    path = model.export(format="onnx", imgsz=1280, opset=12, simplify=True)
    print("exported ->", path)


if __name__ == "__main__":
    main()
