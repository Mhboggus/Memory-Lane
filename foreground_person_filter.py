#!/usr/bin/env python3
"""
Foreground Single-Person Photo Filter

This script scans a source image directory on Google Drive and copies images
that contain exactly one foreground (prominent) person to a target directory.
Background people are allowed provided they are sufficiently farther in depth
and/or smaller (not equally prominent).

Pipeline Components:
1. Person Detection: YOLOv8 (from ultralytics) for bounding boxes & confidences.
2. Depth Estimation: DPT / Depth Anything model for per-pixel relative depth.
3. Foreground Scoring:
   - Size prominence (bounding box area fraction of image).
   - Relative depth (median depth inside box vs global minima).
   - Isolation penalty (IoU / overlap / proximity to other person boxes).
   - Composite foreground score.
4. Selection Rule:
   - Exactly one person must exceed foreground score threshold.
   - All other detected persons must be sufficiently farther (depth margin) or smaller (area ratio).
   - If multiple persons tie within margin, image rejected.

Optional: A tiny neural module (ForegroundClassifier) shows how backpropagation
could be applied to learn weights for combining heuristics if you build a labeled dataset.

Run in Google Colab:
- Mount Drive
- Install dependencies
- Execute script with desired thresholds.

Depth Notes: Depth models produce relative depth. Lower values can mean closer
or farther depending on model; we normalize and treat smaller normalized depth
as closer (adjust if model inverted by checking sample outputs).
"""
import os
import sys
import shutil
import math
import argparse
from dataclasses import dataclass
from typing import List, Tuple, Optional

import torch
from torch import nn
from torchvision import transforms
from PIL import Image

# Lazy imports / will raise instructive error if missing.
try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None

try:
    from transformers import DPTForDepthEstimation, DPTImageProcessor
except ImportError:
    DPTForDepthEstimation = None
    DPTImageProcessor = None

SUPPORTED_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

@dataclass
class PersonBox:
    xyxy: Tuple[float, float, float, float]
    conf: float
    area: float
    median_depth: float = math.inf
    size_frac: float = 0.0
    depth_rank: int = -1
    foreground_score: float = 0.0

class ForegroundClassifier(nn.Module):
    """Example learnable classifier combining heuristics.
    Inputs: [size_frac, depth_rel, isolation, conf]
    depth_rel: 1 - normalized depth (so closer -> larger value)
    isolation: inverse of average IoU with other boxes.
    """
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(4, 16),
            nn.ReLU(),
            nn.Linear(16, 8),
            nn.ReLU(),
            nn.Linear(8, 1),
            nn.Sigmoid(),
        )
    def forward(self, x):
        return self.net(x)

# Heuristic (non-learned) weighting fallback if classifier not trained.
DEFAULT_WEIGHTS = {
    "size_frac": 0.45,
    "depth_rel": 0.35,
    "isolation": 0.10,
    "conf": 0.10,
}


def load_person_detector(model_name: str = "yolov8n.pt"):
    if YOLO is None:
        raise ImportError("ultralytics not installed. Run: pip install ultralytics")
    return YOLO(model_name)


def load_depth_model(model_name: str = "Intel/dpt-large", device: str = "cpu"):
    if DPTForDepthEstimation is None:
        raise ImportError("transformers not installed. Run: pip install transformers timm")
    processor = DPTImageProcessor.from_pretrained(model_name)
    model = DPTForDepthEstimation.from_pretrained(model_name).to(device)
    model.eval()
    return processor, model


def list_images(root: str) -> List[str]:
    paths = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            ext = os.path.splitext(f)[1].lower()
            if ext in SUPPORTED_EXT:
                paths.append(os.path.join(dirpath, f))
    return paths


def run_detection(detector, image_path: str, person_class_id: int = 0, conf_th: float = 0.25) -> List[PersonBox]:
    results = detector(image_path, verbose=False)[0]
    boxes = []
    w, h = results.orig_shape[1], results.orig_shape[0]
    img_area = w * h
    for box, cls, conf in zip(results.boxes.xyxy.cpu().numpy(),
                              results.boxes.cls.cpu().numpy(),
                              results.boxes.conf.cpu().numpy()):
        if int(cls) == person_class_id and conf >= conf_th:
            x1, y1, x2, y2 = box
            area = max(0.0, (x2 - x1) * (y2 - y1))
            boxes.append(PersonBox(xyxy=(x1, y1, x2, y2), conf=float(conf), area=area))
    # Compute size fraction
    for b in boxes:
        b.size_frac = b.area / img_area if img_area > 0 else 0.0
    return boxes


def estimate_depth(processor, model, pil_image: Image.Image, device: str = "cpu") -> torch.Tensor:
    inputs = processor(images=pil_image, return_tensors="pt")
    with torch.no_grad():
        outputs = model(**{k: v.to(device) for k, v in inputs.items()})
        depth = outputs.predicted_depth
    # Resize to original
    depth = torch.nn.functional.interpolate(
        depth.unsqueeze(1), size=pil_image.size[::-1], mode="bicubic", align_corners=False
    ).squeeze()
    # Normalize to [0,1]
    d_min, d_max = depth.min(), depth.max()
    norm_depth = (depth - d_min) / (d_max - d_min + 1e-8)
    return norm_depth.cpu()


def compute_box_depths(boxes: List[PersonBox], depth_map: torch.Tensor):
    for b in boxes:
        x1, y1, x2, y2 = map(int, b.xyxy)
        patch = depth_map[y1:y2, x1:x2]
        if patch.numel() == 0:
            b.median_depth = 1.0
        else:
            b.median_depth = float(patch.median().item())
    # Sort by median_depth ascending (assuming smaller -> closer; adjust if inverted)
    sorted_boxes = sorted(boxes, key=lambda z: z.median_depth)
    for rank, b in enumerate(sorted_boxes):
        b.depth_rank = rank


def iou(a: PersonBox, b: PersonBox) -> float:
    ax1, ay1, ax2, ay2 = a.xyxy
    bx1, by1, bx2, by2 = b.xyxy
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    a_area = (ax2 - ax1) * (ay2 - ay1)
    b_area = (bx2 - bx1) * (by2 - by1)
    denom = a_area + b_area - inter_area + 1e-8
    return inter_area / denom


def compute_isolation(boxes: List[PersonBox]) -> List[float]:
    isolation_scores = []
    for i, bi in enumerate(boxes):
        overlaps = []
        for j, bj in enumerate(boxes):
            if i == j:
                continue
            overlaps.append(iou(bi, bj))
        avg_iou = sum(overlaps) / len(overlaps) if overlaps else 0.0
        isolation_scores.append(1.0 - avg_iou)  # more overlap -> lower isolation
    return isolation_scores


def foreground_scoring(boxes: List[PersonBox], classifier: Optional[ForegroundClassifier] = None):
    if not boxes:
        return
    isolation = compute_isolation(boxes)
    # Depth relative (closer -> value near 1)
    depths = [b.median_depth for b in boxes]
    d_min, d_max = min(depths), max(depths)
    depth_rel = [1.0 - (d - d_min) / (d_max - d_min + 1e-8) for d in depths]

    if classifier is not None and any(p.requires_grad for p in classifier.parameters()):
        classifier.eval()
        with torch.no_grad():
            feats = torch.tensor([[b.size_frac, dr, iso, b.conf] for b, dr, iso in zip(boxes, depth_rel, isolation)], dtype=torch.float32)
            preds = classifier(feats).squeeze().tolist()
        for b, sc in zip(boxes, preds):
            b.foreground_score = float(sc)
    else:
        # Heuristic weighted sum
        for b, dr, iso in zip(boxes, depth_rel, isolation):
            b.foreground_score = (
                DEFAULT_WEIGHTS["size_frac"] * b.size_frac +
                DEFAULT_WEIGHTS["depth_rel"] * dr +
                DEFAULT_WEIGHTS["isolation"] * iso +
                DEFAULT_WEIGHTS["conf"] * b.conf
            )


def select_single_foreground(boxes: List[PersonBox], min_size_frac: float, min_score: float,
                             depth_margin: float, size_margin_ratio: float) -> bool:
    """Return True if exactly one box qualifies as foreground under criteria.
    depth_margin: other persons must have median_depth - fg_depth >= margin OR be smaller.
    size_margin_ratio: other persons must have area <= fg_area * size_margin_ratio unless far enough.
    """
    if not boxes:
        return False
    # Filter candidates meeting base criteria
    candidates = [b for b in boxes if b.size_frac >= min_size_frac and b.foreground_score >= min_score]
    if len(candidates) != 1:
        return False
    fg = candidates[0]
    fg_depth = fg.median_depth
    fg_area = fg.area
    for b in boxes:
        if b is fg:
            continue
        depth_diff = b.median_depth - fg_depth
        size_ok = b.area <= fg_area * size_margin_ratio
        far_enough = depth_diff >= depth_margin
        if not (far_enough or size_ok):
            # Competing prominence
            return False
    return True


def process_image(path: str, detector, depth_proc_model, device: str, args) -> bool:
    try:
        pil = Image.open(path).convert("RGB")
    except Exception:
        return False
    boxes = run_detection(detector, path, conf_th=args.det_conf)
    if not boxes:
        return False
    depth_map = estimate_depth(depth_proc_model[0], depth_proc_model[1], pil, device=device)
    compute_box_depths(boxes, depth_map)
    foreground_scoring(boxes)
    accepted = select_single_foreground(
        boxes,
        min_size_frac=args.min_size_frac,
        min_score=args.min_score,
        depth_margin=args.depth_margin,
        size_margin_ratio=args.size_margin_ratio,
    )
    return accepted


def copy_image(src: str, dst_root: str, preserve_tree: bool = False, base_src: Optional[str] = None):
    if preserve_tree and base_src:
        rel = os.path.relpath(src, base_src)
        out_path = os.path.join(dst_root, rel)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
    else:
        os.makedirs(dst_root, exist_ok=True)
        out_path = os.path.join(dst_root, os.path.basename(src))
    shutil.copy2(src, out_path)


def parse_args():
    p = argparse.ArgumentParser(description="Filter images with exactly one prominent foreground person.")
    p.add_argument("--src", required=True, help="Source image directory (Google Drive path)")
    p.add_argument("--dst", required=True, help="Destination directory for accepted images")
    p.add_argument("--yolo", default="yolov8n.pt", help="YOLOv8 model variant")
    p.add_argument("--depth", default="Intel/dpt-large", help="Depth model name")
    p.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    # Thresholds
    p.add_argument("--det-conf", type=float, default=0.25, help="Detection confidence threshold")
    p.add_argument("--min-size-frac", type=float, default=0.08, help="Minimum area fraction for foreground candidate")
    p.add_argument("--min-score", type=float, default=0.5, help="Minimum composite foreground score")
    p.add_argument("--depth-margin", type=float, default=0.08, help="Minimum relative depth margin for others to be considered background")
    p.add_argument("--size-margin-ratio", type=float, default=0.5, help="Other persons must be at most this fraction of foreground area if similar depth")
    p.add_argument("--preserve-tree", action="store_true", help="Preserve relative folder structure of src")
    p.add_argument("--limit", type=int, default=None, help="Optional max number of processed images")
    return p.parse_args()


def main():
    args = parse_args()
    if not os.path.isdir(args.src):
        print(f"Source directory not found: {args.src}", file=sys.stderr)
        sys.exit(1)
    detector = load_person_detector(args.yolo)
    depth_proc_model = (load_depth_model(args.depth, args.device))
    images = list_images(args.src)
    if args.limit:
        images = images[:args.limit]

    accepted_count = 0
    for idx, img in enumerate(images, 1):
        ok = process_image(img, detector, depth_proc_model, args.device, args)
        if ok:
            copy_image(img, args.dst, args.preserve_tree, args.src)
            accepted_count += 1
        if idx % 50 == 0:
            print(f"Processed {idx}/{len(images)} | Accepted: {accepted_count}")
    print(f"Done. Total images: {len(images)} | Accepted (single foreground person): {accepted_count}")

if __name__ == "__main__":
    main()
