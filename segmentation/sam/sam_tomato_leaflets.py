# Copyright (C) 2026 Raymond Ching-Min Lin
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Tomato: segment the leaflets of one compound leaf per photo with SAM (ViT-H, automatic mask generator) and measure their color.

Framing: one compound leaf lies on a black felt; its leaflets are analysed, stems and rachis are not.

Method (on the photo resized to 2000 x 1500; masks are then scaled back and color is measured on full-resolution pixels)
  Felt region: median-blurred HSV, V < 170, S < 60, hue magenta or S < 20, opened 9 px, largest component, convex hull,
    replaced by its minimum-area rectangle (restores a corner hidden by leaflets). A hand-drawn felt outline can be given per photo.
  Leaflets: SAM automatic masks (points_per_side 32, pred_iou_thresh 0.88, stability_score_thresh 0.92, min region 500 px).
    A mask is kept if >= 85 % of it is leaf-green (OpenCV HSV H 18-50 = 36-100 deg, S >= 50, V >= 60), its area is >= 0.15 % of
    the frame and >= 70 % of it lies inside the felt region (per-photo minimum can be changed).
    Joined masks (a whole compound leaf or touching leaflets, covered by >= 2 smaller candidate masks) are dropped,
    masks >= 50 % inside a larger kept mask are dropped, masks are eroded with a 9 x 9 px kernel (4 px, at 2000 x 1500) to drop edge pixels,
    and fragments < 15 % of the largest leaflet in the photo are dropped.
Values per leaflet (pixel means): S = 1 - 3 min(R,G,B)/(R+G+B), H (HSI, degrees), I, R, G, B (0-1), B/G, R/G, area (full-resolution px),
  % clipped pixels (any channel >= 250), minimum channel. Photo value = leaf-weighted mean (each leaflet counts once).

Usage
  python sam_tomato_leaflets.py --input <folder with JPG photos> --output <output folder> --checkpoint sam_vit_h_4b8939.pth \
      [--overrides overrides.json] [--expected-leaflets 3]
overrides.json (all keys optional; photo names without extension):
  {"felt_min": {"photo": 0.15},                      minimum fraction of a leaflet inside the felt (default 0.7)
   "felt_box": {"photo": [[x, y], [x, y], [x, y], [x, y]]},   hand felt outline as fractions of width, height
                                                     (top-left, top-right, bottom-right, bottom-left)
   "exclude":  {"photo": "reason"}}                  measured and listed, but left out of the photo summary
Outputs: leaflets.csv (one row per leaflet), photos.csv (leaf-weighted mean per photo), id_sheet.jpg, masks/<photo>_leafNN.png.
"""
import argparse, csv, json
from pathlib import Path
import cv2, numpy as np, torch
from PIL import Image, ImageOps
from segment_anything import sam_model_registry, SamAutomaticMaskGenerator

W, H = 2000, 1500
gen = None


def felt_hull(rgb):
    h, s, v = cv2.split(cv2.cvtColor(cv2.medianBlur(rgb, 9), cv2.COLOR_RGB2HSV))
    m = ((v < 170) & (s < 60) & ((h >= 120) | (h <= 8) | (s < 20))).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((9, 9), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m); k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    cs, _ = cv2.findContours((lab == k).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = cv2.convexHull(max(cs, key=cv2.contourArea))
    # the felt is a rectangle, but side leaflets lying over its top corner cut the hull diagonally -> use the minimum-area
    # rectangle around the hull (restores the hidden corner; on uncovered felt it equals the hull up to the rounded corners)
    hull = cv2.boxPoints(cv2.minAreaRect(hull)).astype(np.int32).reshape(-1, 1, 2)
    hm = np.zeros(rgb.shape[:2], np.uint8); cv2.fillPoly(hm, [hull], 1)
    return hm.astype(bool), hull


def vals(px):
    r, g, b = px[:, 0], px[:, 1], px[:, 2]; s = r + g + b + 1e-8
    num = 0.5 * ((r - g) + (r - b)); den = np.sqrt((r - g) ** 2 + (r - b) * (g - b)) + 1e-8; th = np.degrees(np.arccos(np.clip(num / den, -1, 1)))
    m = np.array([r.mean(), g.mean(), b.mean()])
    return dict(S=round(float((1 - 3 * np.minimum(np.minimum(r, g), b) / s).mean()), 5), H=round(float(np.where(b > g, 360 - th, th).mean()), 3),
                I=round(float((s / 3).mean()), 5), R=round(float(m[0]), 5), G=round(float(m[1]), 5), B=round(float(m[2]), 5),
                BG=round(float(m[2] / m[1]), 5), RG=round(float(m[0] / m[1]), 5), clipped_pct=round(float((px.max(1) >= 250 / 255).mean() * 100), 3),
                min_channel="RGB"[int(np.argmin(m))])


def leaflets(rgb, felt, felt_min=0.7):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV); green = (hsv[:, :, 0] >= 18) & (hsv[:, :, 0] <= 50) & (hsv[:, :, 1] >= 50) & (hsv[:, :, 2] >= 60)
    ms = [m for m in gen.generate(rgb) if m["area"] >= 0.0015 * W * H and (green & m["segmentation"]).sum() >= 0.85 * m["area"]
          and (felt & m["segmentation"]).sum() >= felt_min * m["area"]]

    def joined(m):   # e.g. a whole compound leaf or two touching leaflets: covered by >= 2 smaller masks
        parts = sorted([q for q in ms if q is not m and q["area"] < 0.9 * m["area"] and (q["segmentation"] & m["segmentation"]).sum() > 0.8 * q["area"]
                        and q["area"] >= 0.04 * m["area"]], key=lambda q: q["area"]); chosen = []   # smallest first: leaflets before leaflet groups
        for q in parts:
            if all((q["segmentation"] & c["segmentation"]).sum() < 0.2 * q["area"] for c in chosen): chosen.append(q)
        if len(chosen) < 2: return False
        # one mask = two separate side leaflets (no contact); a leaflet is one connected piece -> joined
        nc, _, st, _ = cv2.connectedComponentsWithStats(m["segmentation"].astype(np.uint8), 8)
        if (st[1:, cv2.CC_STAT_AREA] >= 0.2 * m["area"]).sum() >= 2: return True
        cnt, _ = cv2.findContours(m["segmentation"].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); c = max(cnt, key=cv2.contourArea)
        solidity = cv2.contourArea(c) / max(cv2.contourArea(cv2.convexHull(c)), 1)
        if solidity < 0.65: return True     # a whole compound leaf (solidity about 0.55); single lobed leaflets >= 0.71
        cover = np.zeros_like(m["segmentation"])
        for c in chosen: cover |= c["segmentation"]
        if (cover & m["segmentation"]).sum() < 0.7 * m["area"]: return False
        return m["stability_score"] < min(q["stability_score"] for q in chosen) - 0.01 or solidity < 0.8
    ms = sorted([m for m in ms if not joined(m)], key=lambda m: -m["area"]); keep = []
    for m in ms:
        if all((m["segmentation"] & k).sum() < 0.5 * m["area"] for k in keep): keep.append(m["segmentation"])
    keep = [cv2.erode(k.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0 for k in keep]
    keep = [k for k in keep if k.sum() > 0]
    big = max((k.sum() for k in keep), default=0)
    return [k for k in keep if k.sum() >= 0.15 * big]      # fragments (< 15 % of the largest leaflet) dropped


def main():
    global gen
    ap = argparse.ArgumentParser(description="SAM leaflet segmentation and color for tomato compound leaves.")
    ap.add_argument("--input", required=True, help="folder with the photos (.jpg/.png)")
    ap.add_argument("--output", required=True, help="output folder")
    ap.add_argument("--checkpoint", required=True, help="SAM ViT-H checkpoint (sam_vit_h_4b8939.pth)")
    ap.add_argument("--overrides", help="optional JSON file with per-photo felt_min, felt_box and exclude entries")
    ap.add_argument("--expected-leaflets", type=int, default=3, help="warn if a photo gives another number of leaflets (default 3)")
    ap.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    a = ap.parse_args()
    ov = json.loads(Path(a.overrides).read_text(encoding="utf-8")) if a.overrides else {}
    FELT_MIN, FELT_BOX, EXCLUDE = ov.get("felt_min", {}), ov.get("felt_box", {}), ov.get("exclude", {})
    out = Path(a.output); (out / "masks").mkdir(parents=True, exist_ok=True)
    sam = sam_model_registry["vit_h"](checkpoint=a.checkpoint).to(a.device)
    gen = SamAutomaticMaskGenerator(sam, points_per_side=32, pred_iou_thresh=0.88, stability_score_thresh=0.92, min_mask_region_area=500)
    files = sorted(f for f in Path(a.input).iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png"))
    if not files: raise SystemExit(f"no photos in {a.input}")
    rows, tiles = [], []
    for f in files:
        full = np.asarray(ImageOps.exif_transpose(Image.open(f)).convert("RGB")); FH, FW = full.shape[:2]
        small = cv2.resize(full, (W, H), interpolation=cv2.INTER_AREA)
        felt, hull = felt_hull(small)
        if f.stem in FELT_BOX:
            hull = (np.array(FELT_BOX[f.stem]) * [W - 1, H - 1]).astype(np.int32).reshape(-1, 1, 2)
            hm = np.zeros((H, W), np.uint8); cv2.fillPoly(hm, [hull], 1); felt = hm.astype(bool)
        leaves = leaflets(small, felt, FELT_MIN.get(f.stem, 0.7))
        leaves.sort(key=lambda l: (np.nonzero(l)[0].mean(), np.nonzero(l)[1].mean()))      # numbered top to bottom
        fpx = full.astype(np.float32) / 255
        for i, l in enumerate(leaves, 1):
            cv2.imwrite(str(out / "masks" / f"{f.stem}_leaf{i:02d}.png"), l.astype(np.uint8) * 255)
            big = cv2.resize(l.astype(np.uint8), (FW, FH), interpolation=cv2.INTER_NEAREST).astype(bool)
            ys, xs = np.nonzero(l)
            rows.append(dict(photo=f.stem, in_summary=f.stem not in EXCLUDE, note=EXCLUDE.get(f.stem, ""), leaf=i, area_px=int(big.sum()),
                             x=int(xs.mean() * FW / W), y=int(ys.mean() * FH / H), **vals(fpx[big])))
        vis = small.copy()
        cv2.polylines(vis, [hull], True, (255, 255, 0), 6)
        for i, l in enumerate(leaves, 1):
            col = np.array([255, 0, 255]); vis[l] = (0.55 * vis[l] + 0.45 * col).astype(np.uint8)
            cnt, _ = cv2.findContours(l.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); cv2.drawContours(vis, cnt, -1, (255, 255, 255), 3)
            y, x = np.unravel_index(np.argmax(cv2.distanceTransform(l.astype(np.uint8), cv2.DIST_L2, 5)), l.shape)
            cv2.putText(vis, str(i), (x - 18, y + 18), 0, 1.8, (255, 255, 255), 9); cv2.putText(vis, str(i), (x - 18, y + 18), 0, 1.8, (0, 0, 0), 4)
        vis = cv2.resize(vis, (800, 600)); cv2.putText(vis, f.stem, (8, 32), 0, 0.9, (255, 255, 255), 5); cv2.putText(vis, f.stem, (8, 32), 0, 0.9, (0, 0, 200), 2)
        tiles.append(vis)
        print(f.stem, len(leaves), "leaflets", "" if len(leaves) == a.expected_leaflets else f"  <-- WARNING: expected {a.expected_leaflets}, check the id sheet", flush=True)
    tiles += [np.full_like(tiles[0], 255)] * (-len(tiles) % 4)
    Image.fromarray(np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)])).save(out / "id_sheet.jpg", quality=88)
    with open(out / "leaflets.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    # photo value = leaf-weighted mean over its leaflets (excluded photos left out)
    photos = {}
    for r in rows:
        if r["in_summary"]: photos.setdefault(r["photo"], []).append(r)
    prow = []
    for p, rs in photos.items():
        d = dict(photo=p, n_leaflets=len(rs))
        for key in ("S", "H", "I", "R", "G", "B", "BG", "RG"):
            d[key] = round(float(np.mean([r[key] for r in rs])), 5)
        d["min_channel"] = "RGB"[int(np.argmin([d["R"], d["G"], d["B"]]))]; prow.append(d)
    with open(out / "photos.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(prow[0])); w.writeheader(); w.writerows(prow)
    print("saved", out)


if __name__ == "__main__":
    main()
