"""ONNX inference for the loot-marker detector (CPU, onnxruntime).

Loads best.onnx and returns marker detections in ORIGINAL image pixels. This is
the single learned component; its output feeds registration.py (geometry) and
then the existing template matcher (identity).
"""

from __future__ import annotations

from pathlib import Path

import cv2 as cv
import numpy as np
import onnxruntime as ort
from PIL import Image


class Detector:
    def __init__(self, onnx_path, imgsz=1280, conf=0.25, iou=0.45):
        self.sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        self.input = self.sess.get_inputs()[0].name
        self.imgsz, self.conf, self.iou = imgsz, conf, iou

    def _letterbox(self, img: np.ndarray):
        h, w = img.shape[:2]
        s = self.imgsz / max(h, w)
        nw, nh = round(w * s), round(h * s)
        canvas = np.full((self.imgsz, self.imgsz, 3), 114, np.uint8)
        px, py = (self.imgsz - nw) // 2, (self.imgsz - nh) // 2
        canvas[py:py + nh, px:px + nw] = cv.resize(img, (nw, nh), interpolation=cv.INTER_LINEAR)
        return canvas, s, px, py

    def detect(self, image):
        """image: PIL.Image, path, or HxWx3 RGB array.
        Returns (detections, (W, H)) where each detection is
        (cx, cy, w, h, cls, conf) in original image pixels."""
        if isinstance(image, (str, Path)):
            image = np.asarray(Image.open(image).convert("RGB"))
        elif isinstance(image, Image.Image):
            image = np.asarray(image.convert("RGB"))
        H, W = image.shape[:2]
        canvas, s, px, py = self._letterbox(image)
        x = canvas.astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        out = self.sess.run(None, {self.input: x})[0][0].T  # (anchors, 6)
        boxes, scores = out[:, :4], out[:, 4:]
        cls = scores.argmax(1)
        conf = scores.max(1)
        keep = conf >= self.conf
        boxes, cls, conf = boxes[keep], cls[keep], conf[keep]
        if len(boxes) == 0:
            return [], (W, H)
        # cxcywh (letterbox space) -> xywh for NMS
        rects = [[float(b[0] - b[2] / 2), float(b[1] - b[3] / 2), float(b[2]), float(b[3])] for b in boxes]
        idx = cv.dnn.NMSBoxes(rects, conf.tolist(), self.conf, self.iou)
        dets = []
        for i in np.array(idx).ravel():
            b = boxes[i]
            cx = (b[0] - px) / s
            cy = (b[1] - py) / s
            dets.append((float(cx), float(cy), float(b[2] / s), float(b[3] / s), int(cls[i]), float(conf[i])))
        return dets, (W, H)
