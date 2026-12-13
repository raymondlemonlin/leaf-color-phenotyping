# Example: Arabidopsis leaf segmentation

One Arabidopsis tray (12 plants) under N starvation, photographed daily from 0 to 5 days after starvation (DAS), for testing the YOLOv7 leaf segmentation script (`segmentation/yolov7/`).

## Contents

| Folder | Contents |
|---|---|
| `input/` | the six cropped tray photos, 0–5 DAS (`251110_0mM_1_<n>DAS_cropped.jpg`) |
| `expected_output/` | the results of running the script on `input/`: the CSV and Excel summaries for all six photos, and the output images for 0 DAS |

Output files in `expected_output/`:

| File | Contents |
|---|---|
| `individual_leaf_hsi.csv` | one row per detected leaf: leaf ID, box, confidence, mask area, mean H, S, I, R, G, B, and whether it was kept |
| `image_leaf_threshold_summary.csv` | one row per photo: leaf-weighted mean H, S, I, R, G, B of the kept leaves |
| `image_leaf_threshold_summary_matrix.csv` / `.xlsx` | the same summary arranged by day |
| `251110_0mM_1_0DAS_cropped.jpg` | the 0 DAS photo with detection boxes |
| `..._mask.jpg` | all leaf masks |
| `..._leaf.jpg` | leaf pixels only |
| `..._leaf_id.jpg` | leaf IDs |
| `..._leaf_id_not_counted_magenta.jpg`, `..._leaf_excluded_magenta.jpg` | leaves excluded by the saturation or area filters, shown in magenta |

## Run the example

Install YOLOv7 and copy the script as described in `segmentation/yolov7/README.md`. Then run from the `yolov7/seg` folder:

```
python segment/predict_mask_individual_hsi_leafid_threshold_leaf.py \
    --weights <path to this repository>/segmentation/yolov7/weights/arabidopsis_leaf_seg_260518modelorig_best.pt \
    --img-size 512 --conf-thres 0.25 --iou-thres 0.45 \
    --source <path to this repository>/examples/Arabidopsis/input --name example
```
