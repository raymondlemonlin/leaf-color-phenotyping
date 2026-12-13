# Copyright (C) 2026 Raymond Ching-Min Lin
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Cucumber: segment one flat target leaf per photo with SAM (ViT-H, point prompt) and measure its color.

Framing: the target leaf (first true leaf) lies flat on a black felt board below the top 30 % of the frame.

Method
  1. Color mask on the full photo: HSV (OpenCV scale) H 25-95, S >= 40, V >= 60 (felt and soil are grey or dark), opened 5 px.
  2. On a 1/4-scale photo, the prompt point is the deepest pixel of the color mask (distance transform), ignoring the top 30 %
     of the frame = the centre of the large flat leaf.
  3. Of the three SAM candidates, the smallest one with score >= 0.85, >= 90 % inside the color mask and >= 25 % of the
     color-mask area (the whole leaf, not a vein region); if none qualifies, the smallest candidate.
  4. Final mask = SAM mask (scaled to full resolution) AND color mask, largest component, holes filled, eroded 7 px,
     and only color-mask (green) pixels counted.
Values per leaf (pixel means): H (HSI, degrees), S = 1 - 3 min(R,G,B)/(R+G+B), I, R, G, B (0-1), B/G, area, % clipped pixels.

Usage
  python sam_cucumber_leaf.py --input <folder with JPG/PNG photos> --output <output folder> --checkpoint sam_vit_h_4b8939.pth
Outputs: values.csv, masks/<photo>_leaf.png, qc_<photo>.jpg and qc_sheet.jpg (check every mask).
"""
import argparse, csv
from pathlib import Path
import cv2, numpy as np, torch
from segment_anything import sam_model_registry, SamPredictor


def values(bgr, m):
    px = bgr[m > 0].astype(np.float64) / 255; b, g, r = px[:, 0], px[:, 1], px[:, 2]; s_ = r + g + b + 1e-8
    S = 1 - 3 * np.minimum(np.minimum(r, g), b) / s_
    num = 0.5 * ((r - g) + (r - b)); den = np.sqrt((r - g) ** 2 + (r - b) * (g - b)) + 1e-8
    th = np.degrees(np.arccos(np.clip(num / den, -1, 1))); H = np.where(b > g, 360 - th, th)
    return dict(area_px=int(m.sum()), H=round(float(H.mean()), 3), S=round(float(S.mean()), 5), I=round(float((s_ / 3).mean()), 5),
                R=round(float(r.mean()), 5), G=round(float(g.mean()), 5), B=round(float(b.mean()), 5), BG=round(float(b.mean() / g.mean()), 5),
                clipped_pct=round(float((px.max(1) >= 0.999).mean() * 100), 3))


def main():
    ap = argparse.ArgumentParser(description="SAM target-leaf segmentation and color for cucumber photos.")
    ap.add_argument("--input", required=True, help="folder with the photos (.jpg/.png)")
    ap.add_argument("--output", required=True, help="output folder")
    ap.add_argument("--checkpoint", required=True, help="SAM ViT-H checkpoint (sam_vit_h_4b8939.pth)")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()
    out = Path(a.output); (out / "masks").mkdir(parents=True, exist_ok=True)
    pred = SamPredictor(sam_model_registry["vit_h"](checkpoint=a.checkpoint).to(a.device))
    files = sorted(f for f in Path(a.input).iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not files: raise SystemExit(f"no photos in {a.input}")
    rows, tiles = [], []
    for f in files:
        bgr = cv2.imread(str(f)); H0, W0 = bgr.shape[:2]
        h, s, v = cv2.split(cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)); cm = ((h >= 25) & (h <= 95) & (s >= 40) & (v >= 60)).astype(np.uint8)
        cm = cv2.morphologyEx(cm, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        sc = 0.25; small = cv2.resize(bgr, None, fx=sc, fy=sc, interpolation=cv2.INTER_AREA); cms = cv2.resize(cm, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
        dt = cv2.distanceTransform(cms, cv2.DIST_L2, 5); dt[: int(0.30 * dt.shape[0])] = 0; y, x = np.unravel_index(np.argmax(dt), dt.shape)   # prompt on the felt (below top 30 %)
        pred.set_image(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
        masks, scores, _ = pred.predict(point_coords=np.array([[x, y]]), point_labels=np.array([1]), multimask_output=True)
        ok = [i for i in range(3) if scores[i] >= 0.85 and (masks[i] & (cms > 0)).sum() >= 0.9 * masks[i].sum() and masks[i].sum() >= 0.25 * cms.sum()]
        i = min(ok or range(3), key=lambda i: masks[i].sum())
        m = cv2.resize(masks[i].astype(np.uint8), (W0, H0), interpolation=cv2.INTER_NEAREST) & cm
        n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8); m = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
        cnt, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); m = np.zeros_like(m); cv2.drawContours(m, cnt, -1, 1, -1)
        m = (cv2.erode(m, np.ones((7, 7), np.uint8)) & cm)   # holes filled for shape, then only green pixels counted
        cv2.imwrite(str(out / "masks" / f"{f.stem}_leaf.png"), m * 255)
        rows.append(dict(photo=f.stem, sam_score=round(float(scores[i]), 3), **values(bgr, m)))
        vis = bgr.copy(); c2, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); cv2.drawContours(vis, c2, -1, (255, 0, 255), 8)
        cv2.circle(vis, (int(x / sc), int(y / sc)), 40, (0, 255, 255), -1); vis = cv2.resize(vis, (1000, 750))
        cv2.putText(vis, f"{f.stem}  S {rows[-1]['S']:.3f}", (10, 40), 0, 1.2, (0, 0, 255), 3)
        cv2.imwrite(str(out / f"qc_{f.stem}.jpg"), vis, [cv2.IMWRITE_JPEG_QUALITY, 85]); tiles.append(cv2.resize(vis, (600, 450)))
        print(rows[-1], flush=True)
    nc = 5; tiles += [np.full_like(tiles[0], 255)] * (-len(tiles) % nc)
    cv2.imwrite(str(out / "qc_sheet.jpg"), np.vstack([np.hstack(tiles[i:i + nc]) for i in range(0, len(tiles), nc)]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    with open(out / "values.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("saved", out)


if __name__ == "__main__":
    main()
