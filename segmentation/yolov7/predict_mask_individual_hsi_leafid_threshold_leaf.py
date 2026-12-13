# YOLOv5 🚀 by Ultralytics, GPL-3.0 license
# Modified by Raymond Ching-Min Lin (2026): per-leaf HSI/RGB statistics, saturation and area filters,
# leaf-weighted image summaries.
# SPDX-License-Identifier: GPL-3.0-or-later
"""
This code is an implementation of YOLOv7 instance segmentation on leaves of plants.
Five main steps are as follows:
(1) Instance Segmentation.
(2) Assign ids to masks.
(3) Calculate mean (H, S, I, R, G, B) for each id.
(4) Apply filtering threshold.
(5) Summarize H, S, I, R, G, B mean across accepted leaves.
The code automatically create CSV files to save the calculated data.


Inputs
--------------
To enable clean data summarization,
images should be labeled in the form "XXXXX_NDAS.png/jpg"
XXXXX is where you put the name of the group that you want to analyze.
NDAS is where you specify the number of days after starvation.
The summary will automatically tidy up your data according to group and NDAS.

Filtering Threshold Rule
--------------
Only leaves whose mean_S is within [MIN_S_THRESHOLD, MAX_S_THRESHOLD] AND whose
mask_area_px is greater than MINIMUM_PIXEL AND less than or equal to MAXIMUM_PIXEL
are included in the H/S/I/R/G/B final summary.
Excluded leaves are marked in magenta if they fail any of the thresholds.


Summary Page Calculation Rule
----------------------------------
The H/S/I/R/G/B values are calculated only from leaves that are within the threshold.
The per-image H/S/I/R/G/B summary is leaf-weighted:
Each accepted leaf contributes one mean value, regardless of mask size.

Note that to enable representation of leaf area,
accepted_pixels = all pixels identified as leaf by YOLO, based on the union mask.
This includes accepted leaves and excluded leaves.


Outputs
---------------
1. image_leaf_threshold_summary.csv
   One row per image, including included/excluded leaf IDs and the summary H,S,I,R,G,B,
   and accepted_pixels.

2. image_leaf_threshold_summary_matrix.csv
   Sectioned CSV laid out like the provided workbook summary reference, with blocks for:
   H, S, I, R, G, B, accepted_pixels.

3. image_leaf_threshold_summary_matrix.xlsx
   Optional XLSX version if openpyxl is available.

Notes
-----
- H is reported in degrees [0, 360), S in [0, 1], I in [0, 1].
- R, G, B are normalized to [0, 1].
"""

import argparse
import csv
import math
import os
import platform
import re
import sys
from pathlib import Path

import numpy as np
import torch
import torch.backends.cudnn as cudnn

FILE = Path(__file__).resolve()
ROOT = FILE.parents[1]  # YOLOv5 root directory
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))  # add ROOT to PATH
ROOT = Path(os.path.relpath(ROOT, Path.cwd()))  # relative

from models.common import DetectMultiBackend
from utils.dataloaders import IMG_FORMATS, VID_FORMATS, LoadImages, LoadStreams
from utils.general import (
    LOGGER,
    Profile,
    check_file,
    check_img_size,
    check_imshow,
    check_requirements,
    colorstr,
    cv2,
    increment_path,
    non_max_suppression,
    print_args,
    scale_coords,
    strip_optimizer,
    xyxy2xywh,
)
from utils.plots import Annotator, colors, save_one_box
from utils.segment.general import process_mask, scale_masks
from utils.segment.plots import plot_masks
from utils.torch_utils import select_device, smart_inference_mode

try:
    from openpyxl import Workbook
except Exception:
    Workbook = None

EPS = 1e-8

# S thresholds filtering
MIN_S_THRESHOLD = 0.20
MAX_S_THRESHOLD = 0.99
# Pixel (Area) thresholds filtering.
MINIMUM_PIXEL = 10000
MAXIMUM_PIXEL = 90000

MAGENTA_BGR = (255, 0, 255)
MAGENTA_ALPHA = 0.45
LEAF_ID_FONT_SCALE = 0.8
LEAF_ID_THICKNESS = 2
LEAF_ID_TEXT_COLOR = (0, 0, 255)     
LEAF_ID_BG_COLOR = (255, 255, 255)   
LEAF_ID_BG_PADDING = 4
DAS_REGEX = re.compile(r'_(\d+DAS)(?=$|[_-])', re.IGNORECASE)
EXPECTED_DAS_LABELS = [f'{i}DAS' for i in range(7)]


def rgb_pixels_to_stats(rgb_pixels):
    """Convert Nx3 RGB pixels to summary statistics and sums for later aggregation."""
    if rgb_pixels.size == 0:
        return {
            'count': 0,
            'sum_H_deg': 0.0,
            'sum_S': 0.0,
            'sum_I': 0.0,
            'sum_R': 0.0,
            'sum_G': 0.0,
            'sum_B': 0.0,
            'mean_H_deg': np.nan,
            'mean_S': np.nan,
            'mean_I': np.nan,
            'mean_R': np.nan,
            'mean_G': np.nan,
            'mean_B': np.nan,
        }

    rgb = rgb_pixels.astype(np.float32) / 255.0
    r = rgb[:, 0]
    g = rgb[:, 1]
    b = rgb[:, 2]

    intensity = (r + g + b) / 3.0
    min_rgb = np.minimum(np.minimum(r, g), b)
    sum_rgb = r + g + b
    saturation = np.where(sum_rgb > EPS, 1.0 - (3.0 * min_rgb / (sum_rgb + EPS)), 0.0)
    saturation = np.clip(saturation, 0.0, 1.0)

    num = 0.5 * ((r - g) + (r - b))
    den = np.sqrt((r - g) ** 2 + (r - b) * (g - b))
    cos_theta = np.clip(num / (den + EPS), -1.0, 1.0)
    theta = np.arccos(cos_theta)
    hue = np.where(b <= g, theta, 2.0 * np.pi - theta)
    hue_deg = np.degrees(hue)

    gray_mask = (den <= 1e-6) | (saturation <= 1e-6)
    hue_deg = np.where(gray_mask, 0.0, hue_deg)

    return {
        'count': int(rgb.shape[0]),
        'sum_H_deg': float(np.sum(hue_deg)),
        'sum_S': float(np.sum(saturation)),
        'sum_I': float(np.sum(intensity)),
        'sum_R': float(np.sum(r)),
        'sum_G': float(np.sum(g)),
        'sum_B': float(np.sum(b)),
        'mean_H_deg': float(np.mean(hue_deg)),
        'mean_S': float(np.mean(saturation)),
        'mean_I': float(np.mean(intensity)),
        'mean_R': float(np.mean(r)),
        'mean_G': float(np.mean(g)),
        'mean_B': float(np.mean(b)),
    }


def scale_single_mask_to_im0(single_mask, img_shape_hw, im0_shape_hw):
    """Scale one binary mask from inference shape to original image shape."""
    mask_hwc = single_mask[:, :, None].astype(np.uint8)
    scaled = scale_masks(img_shape_hw, mask_hwc, im0_shape_hw)
    scaled = np.asarray(scaled)
    if scaled.ndim == 3:
        scaled = scaled[:, :, 0]
    return (scaled > 0).astype(np.uint8)


def draw_leaf_id(image, xyxy, leaf_id):
    """Draw leaf_id text at the center of the bounding box."""
    x1, y1, x2, y2 = [int(round(float(v))) for v in xyxy]
    cx = int((x1 + x2) / 2)
    cy = int((y1 + y2) / 2)

    text = str(leaf_id)
    font = cv2.FONT_HERSHEY_SIMPLEX
    (text_w, text_h), baseline = cv2.getTextSize(text, font, LEAF_ID_FONT_SCALE, LEAF_ID_THICKNESS)

    bg_x1 = max(cx - text_w // 2 - LEAF_ID_BG_PADDING, 0)
    bg_y1 = max(cy - text_h // 2 - LEAF_ID_BG_PADDING, 0)
    bg_x2 = min(cx + text_w // 2 + LEAF_ID_BG_PADDING, image.shape[1] - 1)
    bg_y2 = min(cy + text_h // 2 + LEAF_ID_BG_PADDING, image.shape[0] - 1)

    cv2.rectangle(image, (bg_x1, bg_y1), (bg_x2, bg_y2), LEAF_ID_BG_COLOR, -1)

    text_x = max(cx - text_w // 2, 0)
    text_y = min(max(cy + text_h // 2, text_h), image.shape[0] - max(baseline, 1))
    cv2.putText(
        image,
        text,
        (text_x, text_y),
        font,
        LEAF_ID_FONT_SCALE,
        LEAF_ID_TEXT_COLOR,
        LEAF_ID_THICKNESS,
        cv2.LINE_AA,
    )


def overlay_mask_with_color(image, binary_mask, color_bgr=(255, 0, 255), alpha=0.45):
    """Overlay a binary mask onto an image using a semi-transparent color."""
    if binary_mask is None:
        return image

    mask_bool = binary_mask.astype(bool)
    if not np.any(mask_bool):
        return image

    output = image.copy()
    color_arr = np.array(color_bgr, dtype=np.float32)
    output_float = output.astype(np.float32)
    output_float[mask_bool] = output_float[mask_bool] * (1.0 - alpha) + color_arr * alpha
    output = np.clip(output_float, 0, 255).astype(np.uint8)
    return output


def parse_batch_and_das(image_stem):
    """Extract batch name and DAS label from image stem like xxx_0DAS."""
    matches = list(DAS_REGEX.finditer(image_stem))
    if not matches:
        return image_stem, 'NA'

    match = matches[-1]
    batch_name = image_stem[:match.start()]
    das_label = match.group(1).upper()
    return batch_name, das_label


def das_sort_key(das_label):
    m = re.match(r'^(\d+)DAS$', str(das_label).upper())
    if m:
        return (0, int(m.group(1)))
    return (1, str(das_label))


def build_ordered_das_labels(summary_rows):
    ordered_das = list(EXPECTED_DAS_LABELS)
    seen_das = set(ordered_das)

    extra_das = []
    for row in summary_rows:
        das = row['das']
        if das not in seen_das:
            seen_das.add(das)
            extra_das.append(das)

    ordered_das.extend(sorted(extra_das, key=das_sort_key))
    return ordered_das


def summarize_image_leaves(image_name, image_stem, frame, leaf_rows, all_detected_leaf_pixels=0):
    """Summarize one image using S thresholds plus minimum/maximum pixel-area filtering.

    The image-level H/S/I/R/G/B summary is leaf-weighted across included leaves.

    Important:
    - H/S/I/R/G/B values are calculated only from included leaves.
    - Each included leaf contributes equally, regardless of mask size.
    - accepted_pixels is total YOLO-detected leaf area from the union mask.
      It includes both included and excluded leaves.
    """
    batch_name, das_label = parse_batch_and_das(image_stem)
    total_leaves = len(leaf_rows)

    included_rows = []
    excluded_rows = []
    s_threshold_excluded_rows = []
    pixel_excluded_rows = []
    min_pixel_excluded_rows = []
    max_pixel_excluded_rows = []

    for row in leaf_rows:
        included_by_s = bool(int(row.get('included_by_s_threshold', 0)))
        included_by_min_pixel = bool(int(row.get('included_by_min_pixel_threshold', 1)))
        included_by_max_pixel = bool(int(row.get('included_by_max_pixel_threshold', 1)))
        included_by_pixel = bool(int(row.get('included_by_pixel_threshold', 0)))
        included_in_summary = bool(
            int(row.get('included_in_summary', int(included_by_s and included_by_pixel)))
        )

        if included_in_summary:
            included_rows.append(row)
        else:
            excluded_rows.append(row)

        if not included_by_s:
            s_threshold_excluded_rows.append(row)
        if not included_by_pixel:
            pixel_excluded_rows.append(row)
        if not included_by_min_pixel:
            min_pixel_excluded_rows.append(row)
        if not included_by_max_pixel:
            max_pixel_excluded_rows.append(row)

    included_ids = [int(row['leaf_id_in_image']) for row in included_rows]
    excluded_ids = [int(row['leaf_id_in_image']) for row in excluded_rows]
    s_threshold_excluded_ids = [int(row['leaf_id_in_image']) for row in s_threshold_excluded_rows]
    pixel_excluded_ids = [int(row['leaf_id_in_image']) for row in pixel_excluded_rows]
    min_pixel_excluded_ids = [int(row['leaf_id_in_image']) for row in min_pixel_excluded_rows]
    max_pixel_excluded_ids = [int(row['leaf_id_in_image']) for row in max_pixel_excluded_rows]

    used_leaf_count = len(included_rows)
    all_detected_leaf_pixels = int(all_detected_leaf_pixels)

    if used_leaf_count <= 0:
        mean_h = np.nan
        mean_s = np.nan
        mean_i = np.nan
        mean_r = np.nan
        mean_g = np.nan
        mean_b = np.nan
    else:
        # IMPORTANT:
        # These image-level means are leaf-weighted. Each accepted leaf contributes one value, regardless of its mask size.
        mean_h = float(sum(float(row['mean_H_deg']) for row in included_rows) / used_leaf_count)
        mean_s = float(sum(float(row['mean_S']) for row in included_rows) / used_leaf_count)
        mean_i = float(sum(float(row['mean_I']) for row in included_rows) / used_leaf_count)
        mean_r = float(sum(float(row['mean_R']) for row in included_rows) / used_leaf_count)
        mean_g = float(sum(float(row['mean_G']) for row in included_rows) / used_leaf_count)
        mean_b = float(sum(float(row['mean_B']) for row in included_rows) / used_leaf_count)

    return {
        'image_name': image_name,
        'image_stem': image_stem,
        'frame': int(frame) if frame is not None else 0,
        'batch_name': batch_name,
        'das': das_label,
        'total_leaves_detected': total_leaves,
        'included_leaf_ids': ';'.join(map(str, included_ids)),
        'excluded_leaf_ids': ';'.join(map(str, excluded_ids)),
        's_threshold_excluded_leaf_ids': ';'.join(map(str, s_threshold_excluded_ids)),
        'pixel_excluded_leaf_ids': ';'.join(map(str, pixel_excluded_ids)),
        'min_pixel_excluded_leaf_ids': ';'.join(map(str, min_pixel_excluded_ids)),
        'max_pixel_excluded_leaf_ids': ';'.join(map(str, max_pixel_excluded_ids)),
        'used_leaf_count': used_leaf_count,
        'min_s_threshold': MIN_S_THRESHOLD,
        'max_s_threshold': MAX_S_THRESHOLD,
        'minimum_pixel': MINIMUM_PIXEL,
        'maximum_pixel': MAXIMUM_PIXEL,
        'mean_H_deg': mean_h,
        'mean_S': mean_s,
        'mean_I': mean_i,
        'mean_R': mean_r,
        'mean_G': mean_g,
        'mean_B': mean_b,
        'accepted_pixels': all_detected_leaf_pixels,
    }


def write_reference_style_summary_csv(csv_path, summary_rows):
    """Write a sectioned CSV laid out like the provided workbook summary sheet."""
    ordered_batches = []
    seen_batches = set()
    for row in summary_rows:
        batch = row['batch_name']
        if batch not in seen_batches:
            seen_batches.add(batch)
            ordered_batches.append(batch)

    ordered_das = build_ordered_das_labels(summary_rows)
    summary_map = {(row['das'], row['batch_name']): row for row in summary_rows}

    sections = [
        ('H', 'mean_H_deg'),
        ('S', 'mean_S'),
        ('I', 'mean_I'),
        ('R', 'mean_R'),
        ('G', 'mean_G'),
        ('B', 'mean_B'),
        ('accepted_pixels', 'accepted_pixels'),
    ]

    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        for sec_idx, (label, field) in enumerate(sections):
            writer.writerow([label] + [''] * len(ordered_batches))
            writer.writerow(['DAS'] + ordered_batches)
            for das in ordered_das:
                row_vals = [das]
                for batch in ordered_batches:
                    item = summary_map.get((das, batch))
                    if item is None:
                        row_vals.append('')
                    else:
                        value = item[field]
                        if value is None or (isinstance(value, float) and math.isnan(value)):
                            row_vals.append('')
                        else:
                            row_vals.append(value)
                writer.writerow(row_vals)
            if sec_idx != len(sections) - 1:
                writer.writerow([])
                writer.writerow([])


def try_write_reference_style_summary_xlsx(xlsx_path, summary_rows):
    """Optionally write an XLSX version matching the sectioned summary layout."""
    if Workbook is None:
        return False

    ordered_batches = []
    seen_batches = set()
    for row in summary_rows:
        batch = row['batch_name']
        if batch not in seen_batches:
            seen_batches.add(batch)
            ordered_batches.append(batch)

    ordered_das = build_ordered_das_labels(summary_rows)
    summary_map = {(row['das'], row['batch_name']): row for row in summary_rows}

    sections = [
        ('H', 'mean_H_deg'),
        ('S', 'mean_S'),
        ('I', 'mean_I'),
        ('R', 'mean_R'),
        ('G', 'mean_G'),
        ('B', 'mean_B'),
        ('accepted_pixels', 'accepted_pixels'),
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = 'summary'

    row_idx = 1
    for sec_idx, (label, field) in enumerate(sections):
        ws.cell(row=row_idx, column=1, value=label)
        row_idx += 1
        ws.cell(row=row_idx, column=1, value='DAS')
        for c_idx, batch in enumerate(ordered_batches, start=2):
            ws.cell(row=row_idx, column=c_idx, value=batch)
        row_idx += 1

        for das in ordered_das:
            ws.cell(row=row_idx, column=1, value=das)
            for c_idx, batch in enumerate(ordered_batches, start=2):
                item = summary_map.get((das, batch))
                if item is not None:
                    value = item[field]
                    if not (isinstance(value, float) and math.isnan(value)):
                        ws.cell(row=row_idx, column=c_idx, value=value)
            row_idx += 1

        if sec_idx != len(sections) - 1:
            row_idx += 2

    wb.save(xlsx_path)
    return True


@smart_inference_mode()
def run(
        weights=ROOT / 'yolov5s-seg.pt',
        source=ROOT / 'data/images',
        data=ROOT / 'data/coco128.yaml',
        imgsz=(640, 640),
        conf_thres=0.25,
        iou_thres=0.45,
        max_det=1000,
        device='',
        view_img=False,
        save_txt=False,
        save_conf=False,
        save_crop=False,
        nosave=False,
        classes=None,
        agnostic_nms=False,
        augment=False,
        visualize=False,
        update=False,
        project=ROOT / 'runs/predict-seg',
        name='exp',
        exist_ok=False,
        line_thickness=3,
        hide_labels=False,
        hide_conf=False,
        half=False,
        dnn=False,
):
    source = str(source)
    save_img = not nosave and not source.endswith('.txt')
    is_file = Path(source).suffix[1:] in (IMG_FORMATS + VID_FORMATS)
    is_url = source.lower().startswith(('rtsp://', 'rtmp://', 'http://', 'https://'))
    webcam = source.isnumeric() or source.endswith('.txt') or (is_url and not is_file)
    if is_url and is_file:
        source = check_file(source)

    save_dir = increment_path(Path(project) / name, exist_ok=exist_ok)
    (save_dir / 'labels' if save_txt else save_dir).mkdir(parents=True, exist_ok=True)
    individual_csv_path = save_dir / 'individual_leaf_hsi.csv'
    summary_csv_path = save_dir / 'image_leaf_threshold_summary.csv'
    summary_matrix_csv_path = save_dir / 'image_leaf_threshold_summary_matrix.csv'
    summary_matrix_xlsx_path = save_dir / 'image_leaf_threshold_summary_matrix.xlsx'

    device = select_device(device)
    model = DetectMultiBackend(weights, device=device, dnn=dnn, data=data, fp16=half)
    stride, names, pt = model.stride, model.names, model.pt
    imgsz = check_img_size(imgsz, s=stride)

    if webcam:
        view_img = check_imshow()
        cudnn.benchmark = True
        dataset = LoadStreams(source, img_size=imgsz, stride=stride, auto=pt)
        bs = len(dataset)
    else:
        dataset = LoadImages(source, img_size=imgsz, stride=stride, auto=pt)
        bs = 1
    vid_path, vid_writer = [None] * bs, [None] * bs

    individual_csv_rows = []
    summary_csv_rows = []

    model.warmup(imgsz=(1 if pt else bs, 3, *imgsz))
    seen, windows, dt = 0, [], (Profile(), Profile(), Profile())

    for path, im, im0s, vid_cap, s in dataset:
        with dt[0]:
            im = torch.from_numpy(im).to(device)
            im = im.half() if model.fp16 else im.float()
            im /= 255
            if len(im.shape) == 3:
                im = im[None]

        with dt[1]:
            visualize_dir = increment_path(save_dir / Path(path).stem, mkdir=True) if visualize else False
            pred, out = model(im, augment=augment, visualize=visualize_dir)
            proto = out[1]

        with dt[2]:
            pred = non_max_suppression(pred, conf_thres, iou_thres, classes, agnostic_nms, max_det=max_det, nm=32)

        for i, det in enumerate(pred):
            seen += 1
            if webcam:
                p, im0, frame = path[i], im0s[i].copy(), dataset.count
                s_this = f'{s}{i}: '
            else:
                p, im0, frame = path, im0s.copy(), getattr(dataset, 'frame', 0)
                s_this = s

            p = Path(p)
            save_path = str(save_dir / p.name)
            txt_path = str(save_dir / 'labels' / p.stem) + ('' if dataset.mode == 'image' else f'_{frame}')
            s_this += '%gx%g ' % im.shape[2:]
            gn = torch.tensor(im0.shape)[[1, 0, 1, 0]]

            im0_original = im0.copy()
            imc = im0.copy() if save_crop else im0
            annotator = Annotator(im0, line_width=line_thickness, example=str(names))
            leaf_id_image = im0_original.copy()
            not_counted_magenta_image = im0_original.copy()
            inst_masks = np.zeros(im0.shape[:2], dtype=np.uint8)
            excluded_masks_union = np.zeros(im0.shape[:2], dtype=np.uint8)
            image_leaf_rows = []

            if len(det):
                masks = process_mask(proto[i], det[:, 6:], det[:, :4], im.shape[2:], upsample=True)
                det[:, :4] = scale_coords(im.shape[2:], det[:, :4], im0.shape).round()

                for c in det[:, 5].unique():
                    n = (det[:, 5] == c).sum()
                    s_this += f"{n} {names[int(c)]}{'s' * (n > 1)}, "

                mcolors = [colors(int(cls), True) for cls in det[:, 5]]
                im_masks = plot_masks(im[i], masks, mcolors)
                annotator.im = scale_masks(im.shape[2:], im_masks, im0.shape)

                mask_union = torch.unsqueeze((0 < torch.sum(masks, axis=0)).to(torch.uint8), dim=2).cpu().numpy()
                inst_masks = scale_masks(im.shape[2:], mask_union, im0.shape)
                inst_masks = np.asarray(inst_masks)
                if inst_masks.ndim == 3:
                    inst_masks = inst_masks[:, :, 0]
                inst_masks = (inst_masks > 0).astype(np.uint8)

                det_cpu = det.detach().cpu().numpy()
                masks_cpu = masks.detach().cpu().numpy()
                image_leaf_counter = 0
                im0_rgb = cv2.cvtColor(im0_original, cv2.COLOR_BGR2RGB)

                for det_idx in range(det_cpu.shape[0]):
                    single_mask = (masks_cpu[det_idx] > 0.5).astype(np.uint8)
                    single_mask_scaled = scale_single_mask_to_im0(single_mask, im.shape[2:], im0.shape)
                    area_px = int(single_mask_scaled.sum())
                    if area_px <= 0:
                        continue

                    image_leaf_counter += 1
                    pixels_rgb = im0_rgb[single_mask_scaled.astype(bool)]
                    stats = rgb_pixels_to_stats(pixels_rgb)
                    x1, y1, x2, y2, conf, cls = det_cpu[det_idx, :6]
                    cls = int(cls)

                    include_by_s = MIN_S_THRESHOLD <= stats['mean_S'] <= MAX_S_THRESHOLD
                    include_by_min_pixel = area_px > MINIMUM_PIXEL
                    include_by_max_pixel = area_px <= MAXIMUM_PIXEL
                    include_by_pixel = include_by_min_pixel and include_by_max_pixel
                    included_in_summary = include_by_s and include_by_pixel

                    reasons = []
                    if not include_by_s:
                        reasons.append('S_threshold')
                    if not include_by_min_pixel:
                        reasons.append('too_small_pixel_area')
                    if not include_by_max_pixel:
                        reasons.append('too_large_pixel_area')
                    excluded_reason = ';'.join(reasons)

                    row = {
                        'image_name': p.name,
                        'image_stem': p.stem,
                        'frame': int(frame) if frame is not None else 0,
                        'leaf_id_in_image': image_leaf_counter,
                        'det_index': int(det_idx),
                        'class_id': cls,
                        'class_name': names[cls],
                        'confidence': float(conf),
                        'bbox_x1': int(round(x1)),
                        'bbox_y1': int(round(y1)),
                        'bbox_x2': int(round(x2)),
                        'bbox_y2': int(round(y2)),
                        'mask_area_px': area_px,
                        'mean_H_deg': stats['mean_H_deg'],
                        'mean_S': stats['mean_S'],
                        'mean_I': stats['mean_I'],
                        'mean_R': stats['mean_R'],
                        'mean_G': stats['mean_G'],
                        'mean_B': stats['mean_B'],
                        'included_by_s_threshold': int(include_by_s),
                        'included_by_min_pixel_threshold': int(include_by_min_pixel),
                        'included_by_max_pixel_threshold': int(include_by_max_pixel),
                        'included_by_pixel_threshold': int(include_by_pixel),
                        'included_in_summary': int(included_in_summary),
                        'minimum_pixel': MINIMUM_PIXEL,
                        'maximum_pixel': MAXIMUM_PIXEL,
                        'excluded_reason': excluded_reason,
                        '_count': stats['count'],
                        '_sum_H_deg': stats['sum_H_deg'],
                        '_sum_S': stats['sum_S'],
                        '_sum_I': stats['sum_I'],
                        '_sum_R': stats['sum_R'],
                        '_sum_G': stats['sum_G'],
                        '_sum_B': stats['sum_B'],
                    }
                    image_leaf_rows.append(row)
                    individual_csv_rows.append({k: v for k, v in row.items() if not k.startswith('_')})

                    draw_leaf_id(leaf_id_image, (x1, y1, x2, y2), image_leaf_counter)
                    draw_leaf_id(not_counted_magenta_image, (x1, y1, x2, y2), image_leaf_counter)

                    if not included_in_summary:
                        excluded_masks_union = np.maximum(excluded_masks_union, single_mask_scaled.astype(np.uint8))
                        not_counted_magenta_image = overlay_mask_with_color(
                            not_counted_magenta_image,
                            single_mask_scaled,
                            color_bgr=MAGENTA_BGR,
                            alpha=MAGENTA_ALPHA,
                        )
                        draw_leaf_id(not_counted_magenta_image, (x1, y1, x2, y2), image_leaf_counter)

                for *xyxy, conf, cls in reversed(det[:, :6]):
                    if save_txt:
                        xywh = (xyxy2xywh(torch.tensor(xyxy).view(1, 4)) / gn).view(-1).tolist()
                        line = (cls, *xywh, conf) if save_conf else (cls, *xywh)
                        with open(f'{txt_path}.txt', 'a') as f:
                            f.write(('%g ' * len(line)).rstrip() % line + '\n')

                    if save_img or save_crop or view_img:
                        c = int(cls)
                        label = None if hide_labels else (names[c] if hide_conf else f'{names[c]} {conf:.2f}')
                        annotator.box_label(xyxy, label, color=(0, 255, 255))

                    if save_crop:
                        c = int(cls)
                        save_one_box(xyxy, imc, file=save_dir / 'crops' / names[c] / f'{p.stem}.jpg', BGR=True)
            else:
                s_this += '(no detections), '

            all_detected_leaf_pixels = int(inst_masks.sum())

            summary_csv_rows.append(
                summarize_image_leaves(
                    p.name,
                    p.stem,
                    frame,
                    image_leaf_rows,
                    all_detected_leaf_pixels=all_detected_leaf_pixels,
                )
            )

            mask_region = cv2.bitwise_and(im0_original, im0_original, mask=(inst_masks * 255).astype(np.uint8))
            leaf_excluded_magenta_image = overlay_mask_with_color(
                mask_region,
                excluded_masks_union,
                color_bgr=MAGENTA_BGR,
                alpha=MAGENTA_ALPHA,
            )
            im0_result = annotator.result()

            if view_img:
                if platform.system() == 'Linux' and p not in windows:
                    windows.append(p)
                    cv2.namedWindow(str(p), cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
                    cv2.resizeWindow(str(p), im0_result.shape[1], im0_result.shape[0])
                cv2.imshow(str(p), im0_result)
                cv2.waitKey(1)

            if save_img:
                if dataset.mode == 'image':
                    cv2.imwrite(save_path, im0_result)
                    cv2.imwrite(save_path + '_leaf.jpg', mask_region)
                    cv2.imwrite(save_path + '_leaf_excluded_magenta.jpg', leaf_excluded_magenta_image)
                    cv2.imwrite(save_path + '_mask.jpg', (inst_masks * 255).astype(np.uint8))
                    cv2.imwrite(save_path + '_leaf_id.jpg', leaf_id_image)
                    cv2.imwrite(save_path + '_leaf_id_not_counted_magenta.jpg', not_counted_magenta_image)
                else:
                    if vid_path[i] != save_path:
                        vid_path[i] = save_path
                        if isinstance(vid_writer[i], cv2.VideoWriter):
                            vid_writer[i].release()
                        if vid_cap:
                            fps = vid_cap.get(cv2.CAP_PROP_FPS)
                            w = int(vid_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                            h = int(vid_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                        else:
                            fps, w, h = 30, im0_result.shape[1], im0_result.shape[0]
                        save_path = str(Path(save_path).with_suffix('.mp4'))
                        vid_writer[i] = cv2.VideoWriter(save_path, cv2.VideoWriter_fourcc(*'mp4v'), fps, (w, h))
                    vid_writer[i].write(im0_result)

            LOGGER.info(f"{s_this}{dt[1].dt * 1E3:.1f}ms")

    individual_fieldnames = [
        'image_name', 'image_stem', 'frame', 'leaf_id_in_image', 'det_index',
        'class_id', 'class_name', 'confidence',
        'bbox_x1', 'bbox_y1', 'bbox_x2', 'bbox_y2',
        'mask_area_px', 'mean_H_deg', 'mean_S', 'mean_I',
        'mean_R', 'mean_G', 'mean_B',
        'included_by_s_threshold',
        'included_by_min_pixel_threshold',
        'included_by_max_pixel_threshold',
        'included_by_pixel_threshold',
        'included_in_summary',
        'minimum_pixel',
        'maximum_pixel',
        'excluded_reason',
    ]
    with open(individual_csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=individual_fieldnames)
        writer.writeheader()
        writer.writerows(individual_csv_rows)

    summary_fieldnames = [
        'image_name', 'image_stem', 'frame', 'batch_name', 'das',
        'total_leaves_detected', 'included_leaf_ids', 'excluded_leaf_ids',
        's_threshold_excluded_leaf_ids', 'pixel_excluded_leaf_ids',
        'min_pixel_excluded_leaf_ids', 'max_pixel_excluded_leaf_ids',
        'used_leaf_count', 'min_s_threshold', 'max_s_threshold',
        'minimum_pixel', 'maximum_pixel',
        'mean_H_deg', 'mean_S', 'mean_I', 'mean_R', 'mean_G', 'mean_B',
        'accepted_pixels',
    ]
    with open(summary_csv_path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=summary_fieldnames)
        writer.writeheader()
        writer.writerows(summary_csv_rows)

    write_reference_style_summary_csv(summary_matrix_csv_path, summary_csv_rows)
    xlsx_written = try_write_reference_style_summary_xlsx(summary_matrix_xlsx_path, summary_csv_rows)

    t = tuple(x.t / max(seen, 1) * 1E3 for x in dt)
    LOGGER.info(f'Speed: %.1fms pre-process, %.1fms inference, %.1fms NMS per image at shape {(1, 3, *imgsz)}' % t)
    if save_txt or save_img:
        s = f"\n{len(list(save_dir.glob('labels/*.txt')))} labels saved to {save_dir / 'labels'}" if save_txt else ''
        LOGGER.info(f"Results saved to {colorstr('bold', save_dir)}{s}")
    LOGGER.info(f'Individual-mask HSI/RGB CSV saved to {individual_csv_path}')
    LOGGER.info(f'Per-image threshold summary CSV saved to {summary_csv_path}')
    LOGGER.info(f'Reference-style threshold summary matrix CSV saved to {summary_matrix_csv_path}')
    if xlsx_written:
        LOGGER.info(f'Reference-style threshold summary matrix XLSX saved to {summary_matrix_xlsx_path}')
    if update:
        strip_optimizer(weights[0])


def parse_opt():
    parser = argparse.ArgumentParser()
    parser.add_argument('--weights', nargs='+', type=str, default=ROOT / 'yolov5s-seg.pt', help='model path(s)')
    parser.add_argument('--source', type=str, default=ROOT / 'data/images', help='file/dir/URL/glob, 0 for webcam')
    parser.add_argument('--data', type=str, default=ROOT / 'data/coco128.yaml', help='(optional) dataset.yaml path')
    parser.add_argument('--imgsz', '--img', '--img-size', nargs='+', type=int, default=[640], help='inference size h,w')
    parser.add_argument('--conf-thres', type=float, default=0.25, help='confidence threshold')
    parser.add_argument('--iou-thres', type=float, default=0.45, help='NMS IoU threshold')
    parser.add_argument('--max-det', type=int, default=1000, help='maximum detections per image')
    parser.add_argument('--device', default='', help='cuda device, i.e. 0 or 0,1,2,3 or cpu')
    parser.add_argument('--view-img', action='store_true', help='show results')
    parser.add_argument('--save-txt', action='store_true', help='save results to *.txt')
    parser.add_argument('--save-conf', action='store_true', help='save confidences in --save-txt labels')
    parser.add_argument('--save-crop', action='store_true', help='save cropped prediction boxes')
    parser.add_argument('--nosave', action='store_true', help='do not save images/videos')
    parser.add_argument('--classes', nargs='+', type=int, help='filter by class: --classes 0, or --classes 0 2 3')
    parser.add_argument('--agnostic-nms', action='store_true', help='class-agnostic NMS')
    parser.add_argument('--augment', action='store_true', help='augmented inference')
    parser.add_argument('--visualize', action='store_true', help='visualize features')
    parser.add_argument('--update', action='store_true', help='update all models')
    parser.add_argument('--project', default=ROOT / 'runs/predict-seg', help='save results to project/name')
    parser.add_argument('--name', default='exp', help='save results to project/name')
    parser.add_argument('--exist-ok', action='store_true', help='existing project/name ok, do not increment')
    parser.add_argument('--line-thickness', default=3, type=int, help='bounding box thickness (pixels)')
    parser.add_argument('--hide-labels', default=False, action='store_true', help='hide labels')
    parser.add_argument('--hide-conf', default=False, action='store_true', help='hide confidences')
    parser.add_argument('--half', action='store_true', help='use FP16 half-precision inference')
    parser.add_argument('--dnn', action='store_true', help='use OpenCV DNN for ONNX inference')
    opt = parser.parse_args()
    opt.imgsz *= 2 if len(opt.imgsz) == 1 else 1
    print_args(vars(opt))
    return opt


def main(opt):
    check_requirements(exclude=('tensorboard', 'thop'))
    run(**vars(opt))


if __name__ == "__main__":
    opt = parse_opt()
    main(opt)
