# Copyright (C) 2026 Raymond Ching-Min Lin
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Taiwanese cabbage: segment one target leaf per photo with SAM (ViT-H, point prompt) and measure its color.

Framing: portrait phone photo, the target leaf lies flat on a black felt with its petiole at the TOP edge of the frame,
an orange reference card at the left.

Method
  1. Green mask: HSV (OpenCV scale) H 25-95, S >= 40, V >= 40, opened 7 px.
  2. Positive prompt = the deepest pixel of the green mask (distance transform) within x 20-85 %, y 0-45 % of the frame.
     Negative prompts = the orange card (HSV H 5-22, S >= 120) and three felt points.
  3. Of the three SAM candidates, the largest one with score >= 0.85 and <= 30 % of the frame
     (if none qualifies, the largest candidate).
  4. Largest connected component, holes filled; a 41 px opening keeps the piece containing the prompt
     (cuts neighbouring leaves joined at the top edge); eroded 5 px to drop mixed leaf/background edge pixels.
  5. Optional hand prompts after visual QC: a box [x1, y1, x2, y2] per photo (--boxes JSON file); the box centre is then
     the positive point and the candidate with the highest score is used.
Values per leaf (pixel means): H (HSI, degrees), S = 1 - 3 min(R,G,B)/(R+G+B), I, R, G, B (0-1), B/G, R/G, % clipped pixels; plus the mean
color of the orange card and the median grey of the felt as light references.

Usage
  python sam_cabbage_leaf.py --input <folder with PNG/JPG photos> --output <output folder> \
      --checkpoint sam_vit_h_4b8939.pth [--boxes boxes.json] [--device cuda]
Outputs: values.csv, masks/<photo>_mask.png, qc_sheet.jpg (check every mask).
"""
import argparse, csv, json
from pathlib import Path
import cv2, numpy as np, torch
from PIL import Image
from segment_anything import sam_model_registry, SamPredictor

EPS = 1e-8


def portrait(a):
    return np.rot90(a).copy() if a.shape[1] > a.shape[0] else a


def stats(rgb, mask):
    px = rgb[mask].astype(np.float64) / 255.0; r, g, b = px[:, 0], px[:, 1], px[:, 2]; s_ = r + g + b
    sat = np.where(s_ > EPS, 1 - 3 * np.minimum(np.minimum(r, g), b) / (s_ + EPS), 0.0)
    num = 0.5 * ((r - g) + (r - b)); den = np.sqrt((r - g) ** 2 + (r - b) * (g - b))
    th = np.degrees(np.arccos(np.clip(num / (den + EPS), -1.0, 1.0)))
    hue = np.where((den <= 1e-6) | (sat <= 1e-6), 0.0, np.where(b <= g, th, 360.0 - th))   # HSI hue, degrees (grey pixels 0, as in the YOLO script)
    return dict(H=hue.mean(), R=r.mean(), G=g.mean(), B=b.mean(), BG=b.mean() / g.mean(), RG=r.mean() / g.mean(), S=sat.mean(), I=(s_ / 3).mean(),
                clipped_pct=(px.max(1) >= 0.999).mean() * 100)


def main():
    ap = argparse.ArgumentParser(description="SAM target-leaf segmentation and color for Taiwanese cabbage photos.")
    ap.add_argument("--input", required=True, help="folder with the photos (.png/.jpg)")
    ap.add_argument("--output", required=True, help="output folder")
    ap.add_argument("--checkpoint", required=True, help="SAM ViT-H checkpoint (sam_vit_h_4b8939.pth)")
    ap.add_argument("--boxes", help="optional JSON file {photo name without extension: [x1, y1, x2, y2]} of hand prompts")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()
    out = Path(a.output); (out / "masks").mkdir(parents=True, exist_ok=True)
    BOX = json.loads(Path(a.boxes).read_text(encoding="utf-8")) if a.boxes else {}
    pred = SamPredictor(sam_model_registry["vit_h"](checkpoint=a.checkpoint).to(a.device))
    files = sorted(f for f in Path(a.input).iterdir() if f.suffix.lower() in (".png", ".jpg", ".jpeg"))
    if not files: raise SystemExit(f"no photos in {a.input}")
    rows, tiles = [], []
    for f in files:
        png = portrait(np.asarray(Image.open(f).convert("RGB"))); H, W = png.shape[:2]
        hsv = cv2.cvtColor(png, cv2.COLOR_RGB2HSV)
        gm = ((hsv[..., 0] >= 25) & (hsv[..., 0] <= 95) & (hsv[..., 1] >= 40) & (hsv[..., 2] >= 40)).astype(np.uint8)
        gm = cv2.morphologyEx(gm, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
        roi = np.zeros_like(gm); roi[:int(0.45 * H), int(0.20 * W):int(0.85 * W)] = 1
        dt = cv2.distanceTransform(gm & roi, cv2.DIST_L2, 5); y, x = np.unravel_index(np.argmax(dt), dt.shape)
        org = ((hsv[..., 0] >= 5) & (hsv[..., 0] <= 22) & (hsv[..., 1] >= 120)).astype(np.uint8)          # orange card
        oy, ox = (np.argwhere(org).mean(0).astype(int) if org.sum() > 500 else (int(0.2 * H), int(0.12 * W)))
        neg = [[ox, oy], [0.5 * W, 0.6 * H], [0.15 * W, 0.45 * H], [0.85 * W, 0.45 * H]]
        pred.set_image(png)
        if f.stem in BOX:
            bx = np.array(BOX[f.stem], float); x, y = int((bx[0] + bx[2]) / 2), int((bx[1] + bx[3]) / 2)
            ms, sc, _ = pred.predict(point_coords=np.array([[x, y]]), point_labels=np.array([1]), box=bx[None, :], multimask_output=True); k = int(np.argmax(sc))
        else:
            ms, sc, _ = pred.predict(point_coords=np.array([[x, y]] + neg), point_labels=np.array([1, 0, 0, 0, 0]), multimask_output=True)
            ok = [k for k in range(3) if sc[k] >= 0.85 and ms[k].sum() <= 0.30 * H * W]; k = max(ok or range(3), key=lambda k: ms[k].sum())
        m = ms[k].astype(np.uint8); n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8); m = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
        cnt, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); m = np.zeros_like(m); cv2.drawContours(m, cnt, -1, 1, -1)
        op = cv2.morphologyEx(m, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
        n, lab, st, _ = cv2.connectedComponentsWithStats(op, 8)
        if n > 1:
            keep = lab[y, x] if lab[y, x] > 0 else 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
            m = m & cv2.dilate((lab == keep).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
        m = cv2.erode(m, np.ones((5, 5), np.uint8))
        ps = stats(png, m.astype(bool))
        rec = dict(photo=f.stem, file=f.name, hand_box=f.stem in BOX, mask_px=int(m.sum()), sam_score=round(float(sc[k]), 3),
                   **{q: round(float(v), 5) for q, v in ps.items()}, min_channel=min("RGB", key=lambda c: ps[c]))
        card = png[org.astype(bool)].astype(float).mean(0) if org.sum() > 500 else [np.nan] * 3
        felt = png[(hsv[..., 1] < 60) & (hsv[..., 2] > 30) & (hsv[..., 2] < 200) & ~m.astype(bool)].astype(float)
        rec.update(card_R=round(card[0], 1), card_G=round(card[1], 1), card_B=round(card[2], 1), felt_grey=round(float(np.median(felt.mean(1))), 1))
        rows.append(rec)
        cv2.imwrite(str(out / "masks" / f"{f.stem}_mask.png"), m * 255)
        vis = cv2.cvtColor(png, cv2.COLOR_RGB2BGR); c2, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); cv2.drawContours(vis, c2, -1, (255, 0, 255), 4)
        cv2.circle(vis, (int(x), int(y)), 10, (0, 255, 255), -1); vis = cv2.resize(vis, (240, 320)); cv2.putText(vis, f.stem[-14:], (4, 18), 0, 0.45, (0, 0, 255), 1); tiles.append(vis)
        print(f"{f.stem}: S {ps['S']:.4f}  B/G {ps['BG']:.3f}  mask {rec['mask_px']} px  score {rec['sam_score']}", flush=True)
    nc = 10; tiles += [np.full_like(tiles[0], 255)] * (-len(tiles) % nc)
    cv2.imwrite(str(out / "qc_sheet.jpg"), np.vstack([np.hstack(tiles[j:j + nc]) for j in range(0, len(tiles), nc)]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    with open(out / "values.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("saved", out)


if __name__ == "__main__":
    main()
