# YOLOv7 leaf segmentation (with custom trained models for Arabidopsis and bok choy)

Instance segmentation of individual leaves with YOLOv7, followed by per-leaf color statistics (HSI and RGB) and an image-level summary. Used for Arabidopsis, bok choy and sweet basil in our study.

## What the script does

`predict_mask_individual_hsi_leafid_threshold_leaf.py`:

1. Segments each leaf in the image (YOLOv7 instance segmentation) and gives each mask a leaf ID.
2. Converts every pixel of each leaf to HSI and averages H, S, I, R, G and B over the leaf. Saturation is calculated per pixel, S = 1 − 3·min(R, G, B)/(R + G + B), before averaging.
3. Keeps a leaf only if its mean S is between 0.20 and 0.99 and its mask area is greater than 10,000 px and at most 90,000 px (in the original image). Excluded leaves are drawn in magenta in the output images.
4. Averages the kept leaves to one value per image, each leaf counting equally regardless of its size.

The thresholds are set at the top of the script (`MIN_S_THRESHOLD`, `MAX_S_THRESHOLD`, `MINIMUM_PIXEL`, `MAXIMUM_PIXEL`). The area thresholds were chosen for our image size and camera distance; adjust them for your own images.


## Files

| Path | Contents |
|---|---|
| `predict_mask_individual_hsi_leafid_threshold_leaf.py` | segmentation + per-leaf color script |
| `weights/arabidopsis_leaf_seg_260518modelorig_best.pt` | trained model for Arabidopsis, also used for sweet basil (training run `260518modelorig`) |
| `weights/bokchoy_leaf_seg_260519bcmodel_best.pt` | trained model for bok choy (training run `260519bcmodel`) |
| `training/leaf_seg_arabidopsis.yaml`, `training/leaf_seg_bokchoy.yaml` | dataset files for training |
| `training/hyp_leaf_seg.yaml` | training hyperparameters (identical for both models) |
| `training/opt_arabidopsis.yaml`, `training/opt_bokchoy.yaml` | full training options recorded by YOLOv7 for each run |

## Installation

The script runs inside the YOLOv7 segmentation code (https://github.com/ws6125/yolov7, GPL-3.0), which provides the model and utility modules it imports. It must be placed in the fork's `seg/segment/` folder.

```
git clone https://github.com/ws6125/yolov7
cd yolov7
git checkout 4c795a7
cd seg
pip install -r requirements.txt
```

Then copy `predict_mask_individual_hsi_leafid_threshold_leaf.py` from this folder into `yolov7/seg/segment/`.

A CUDA-capable NVIDIA GPU is recommended (we used an RTX 4500 Ada with CUDA 12.6); the script also runs on CPU with `--device cpu`, more slowly. `openpyxl` is optional and only needed for the Excel summary.

## Input images

- Crop the images to the plants you want to analyze before running the script (cropping is specific to each imaging setup and is not included here).
- Name each image `<group>_<n>DAS.png` or `.jpg`, e.g. `0mM_1_0DAS.png`. The script reads the group and the day (`0DAS`–`6DAS`) from the file name to arrange the summary tables.

## Usage

Run from the `yolov7/seg` folder:

```
python segment/predict_mask_individual_hsi_leafid_threshold_leaf.py \
    --weights <path to this repository>/segmentation/yolov7/weights/arabidopsis_leaf_seg_260518modelorig_best.pt \
    --img-size 512 --conf-thres 0.25 --iou-thres 0.45 \
    --source <folder with cropped images> --name run1
```

Use `bokchoy_leaf_seg_260519bcmodel_best.pt` for bok choy. These are the settings used in our study (inference size 512 px, confidence threshold 0.25, NMS IoU threshold 0.45).

For bok choy we measured one target leaf per plant (each image cropped to one plant): we identified the leaf on the `<image>_leaf_id.jpg` output and took that leaf's row in `individual_leaf_hsi.csv`. The S and area filters are not used for bok choy.

For sweet basil we used the Arabidopsis model with the same settings and counted all leaves regardless of size: at the top of the script set `MINIMUM_PIXEL = 0` and `MAXIMUM_PIXEL = 10**10` (no area limit), and `MIN_S_THRESHOLD = 0.10`, `MAX_S_THRESHOLD = 0.99`.

## Output

Results are written to `yolov7/seg/runs/predict-seg/<name>/`:

| File | Contents |
|---|---|
| `individual_leaf_hsi.csv` | one row per detected leaf: leaf ID, box, confidence, mask area, mean H, S, I, R, G, B, and whether it was kept |
| `image_leaf_threshold_summary.csv` | one row per image: kept and excluded leaf IDs, leaf-weighted mean H, S, I, R, G, B, and total leaf pixels |
| `image_leaf_threshold_summary_matrix.csv` (and `.xlsx`) | the same summary arranged in blocks (H, S, I, R, G, B, leaf pixels) by group and day |
| image files | the input images with the leaf masks and IDs drawn on them |

H is in degrees (0–360); S, I, R, G and B are on a 0–1 scale. The CSV files are written when the run finishes.

## Exceptions
The following additional changes for specifics experiments in this study were made.

(1) For the light-intensity test (Fig. 5a) we set `MIN_S_THRESHOLD = 0`, because at 15,890 lx the saturation of many leaves falls below 0.20.

(2) For fluorescent lighting in Fig. 5c, the dark rims of the seedholders for Arabidopsis look brown and the model sometimes segments them as leaves. For these images we excluded masks with a mean hue below 45°(HSI). Images taken at a low white balance (mask transfer)

(3) In our white-balance test with the 48-MP camera (Fig. 5d,e), the model did not segment the leaves reliably in the 4000 K images. Because all white-balance settings of a tray were captured from the same camera position on the same day, we segmented the leaves in the 6500 K image and applied the masks of its kept leaves to the 4000 K image. Color was then averaged over the pixels of each transferred mask and over the leaves (each leaf counting equally), as in the main script; the S and area filters were not applied again. The code for this step is available on request.

## Retraining

Both models were trained with the fork's unmodified `segment/train.py`, starting from `yolov5s-seg.pt`. Place the training data (see Data below) under `yolov7/seg/data/` and copy the `training/` files into `yolov7/seg/data/`, then run from `yolov7/seg`:

```
python segment/train.py --data data/leaf_seg_arabidopsis.yaml --hyp data/hyp_leaf_seg.yaml \
    --cfg models/segment/yolov7-seg.yaml --weights yolov5s-seg.pt \
    --img 256 --batch-size 48 --epochs 1000 --patience 100 --device 0 --name arabidopsis
```

For bok choy, use `--data data/leaf_seg_bokchoy.yaml`. The recorded options of our runs are in `training/opt_*.yaml` (these refer to the single dataset file `data/leaf_seg.yaml` that we used at the time, which held the Arabidopsis or bok choy training set for the respective run).


## Describing this method in a publication

If you use this code or the trained models, please cite our paper (see [Citation](../../README.md#citation) in the main README) and YOLOv7 (Wang C.-Y., Bochkovskiy A., Liao H.-Y. M., 2023, CVPR).

## License

GPL-3.0-or-later (see LICENSE in the repository root). The script is a modified version of the YOLOv5/YOLOv7 segmentation prediction code (GPL-3.0).
