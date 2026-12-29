# SAM leaf segmentation (Taiwanese cabbage, cucumber, tomato)

Leaf segmentation with the Segment Anything Model (SAM, ViT-H) without additional training, followed by per-leaf color statistics. Used for Taiwanese cabbage, cucumber and tomato in our study, where photos were taken with a phone (portable phnotyping system) (cabbage) or the handheld phenotyping system (cucumber, tomato).

| Script | Crop | What is measured | SAM mode |
|---|---|---|---|
| `sam_cabbage_leaf.py` | Taiwanese cabbage | one target leaf per photo | point prompt (+ negative points), optional hand box |
| `sam_cucumber_leaf.py` | cucumber | one target leaf (first true leaf) per photo | point prompt |
| `sam_tomato_leaflets.py` | tomato | all leaflets of one compound leaf per photo | automatic mask generator |

Each script finds the prompt automatically from a green color mask, picks one of SAM's candidate masks by score, size and color, cleans the mask (largest piece, holes filled, edges eroded) and measures the pixels inside it. The full method is described at the top of each script.

## Requirements

- Python 3 with `torch`, `segment-anything` (https://github.com/facebookresearch/segment-anything), `opencv-python`, `numpy` and `pillow`
- SAM ViT-H checkpoint `sam_vit_h_4b8939.pth`: https://dl.fbaipublicfiles.com/segment_anything/sam_vit_h_4b8939.pth (about 2.4 GB, not included here)
- A CUDA GPU is recommended; `--device cpu` works but is slow, especially for the tomato automatic mask generator.

```
pip install torch opencv-python numpy pillow
pip install git+https://github.com/facebookresearch/segment-anything.git
```

## Photo setup

The automatic prompts depend on how the photos were framed:

- **Cabbage:** portrait photo, the target leaf lies flat on a grey felt with its petiole at the top edge of the frame, an orange reference card at the left.
- **Cucumber:** the target leaf lies flat on a dark felt board, below the top 30 % of the frame.
- **Tomato:** one compound leaf lies on a black felt; its leaflets are measured, stems and rachis are not.

If the setups are different, adjust the prompt region and color thresholds in the script.

## Usage

```
python sam_cabbage_leaf.py   --input <photos> --output <out> --checkpoint sam_vit_h_4b8939.pth [--boxes boxes.json]
python sam_cucumber_leaf.py  --input <photos> --output <out> --checkpoint sam_vit_h_4b8939.pth
python sam_tomato_leaflets.py --input <photos> --output <out> --checkpoint sam_vit_h_4b8939.pth [--overrides overrides.json] [--expected-leaflets 3]
```

`--input` is a folder of photos (PNG or JPG); every photo in it is processed.

## Checking the masks and hand corrections

To ensure correctness, the QC images (`qc_sheet.jpg`, or `id_sheet.jpg` for tomato), which draw every mask on its photo, needs to be checked before data is credible. When an automatic mask is wrong (for example a neighbouring leaf, a finger or part of the leaf missing), add a hand correction and run the photo again:

- **Cabbage** (`--boxes`): a box around the target leaf, `{"photo name": [x1, y1, x2, y2]}` in pixels of the portrait image.
- **Tomato** (`--overrides`): a hand felt outline (`felt_box`), a lower minimum fraction on the felt for leaflets lying across its edge (`felt_min`), or photos to leave out of the summary (`exclude`); see the top of the script for the format.

In our study, hand corrections were used when segmentation errors were identified manually.

## Output

| Script | Files |
|---|---|
| cabbage | `values.csv` (one row per photo: leaf H, S, I, R, G, B, B/G, R/G, % clipped, mask size, SAM score), `masks/`, `qc_sheet.jpg` |
| cucumber | `values.csv` (one row per photo: leaf H, S, I, R, G, B, B/G, area, % clipped, SAM score), `masks/`, `qc_<photo>.jpg`, `qc_sheet.jpg` |
| tomato | `leaflets.csv` (one row per leaflet), `photos.csv` (leaf-weighted mean per photo: each leaflet counts once), `masks/`, `id_sheet.jpg` |

Saturation is calculated per pixel, S = 1 − 3·min(R, G, B)/(R + G + B), and then averaged over the mask. H is in degrees (HSI); S, I, R, G and B are on a 0–1 scale.

## Describing this method in a publication

If you use these scripts, please cite our paper (see [Citation](../../README.md#citation) in the main README) and SAM (Kirillov A. et al., 2023, Segment Anything, ICCV).

## License

GPL-3.0-or-later (see LICENSE in the repository root). SAM and its model weights are a separate project (Apache-2.0) and are not included here.
