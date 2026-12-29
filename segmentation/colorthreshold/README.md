# Color-threshold leaf pixels (maize)

Python script that separates leaf pixels from the background by color thresholds in HSI color space and measures their color. Used for maize in our study, where a straight section of the leaf blade was cropped from each photo and analyzed.

## What the script does

`rgb2rgbthreshold.py`, for each cropped image:

1. Takes every pixel that is not exactly black (RGB 0, 0, 0) as a candidate, so areas you blacked out while cropping are ignored.
2. Converts each pixel to HSI (H normalized to 0–1) and keeps the pixels that pass the thresholds. Our maize setting: **H ≥ 0.10 and S ≥ 0.10**, no other limits (experiment 260920 was analysed with S ≥ 0.11, which changes its mean S by less than 0.0001).
3. Reports, before and after filtering, the mean, first and third quartile of H, S, I, R, G and B, and the number of accepted and rejected pixels.

Saturation is calculated per pixel, S = 1 − 3·min(R, G, B)/(R + G + B), and then averaged over the accepted pixels.

The thresholds are set in the **USER SETTINGS** block near the end of the script (`H_MIN`, `H_MAX`, `S_MIN`, ... `B_MAX`, all on a 0–1 scale; `None` switches a limit off). Adjust them for your crop and background.

## Requirements

- Python 3 with `torch`, `opencv-python`, `numpy`, `pandas`, `matplotlib`, `seaborn`, `tqdm`, and `openpyxl` or `xlsxwriter` for the Excel summary
- A GPU is used if available, but not required.

```
pip install torch opencv-python numpy pandas matplotlib seaborn tqdm openpyxl
```

## Input images

- Crop each photo to the leaf region you want to measure before running the script (cropping depends on the imaging setup and is not included here). Pixels set to pure black are ignored.
- To get the summary table arranged by group and day, name the images `<group>_<n>DAS.png` (or `.jpg`), e.g. `260920_ZM_C_1_0DAS.png`. A `_leaf` suffix before the extension is also accepted.

## Usage

```
python rgb2rgbthreshold.py
```

The script asks for the image file or folder, and whether to also save histograms and boxplots.

## Output

A folder `hsi_threshold_review/` is created inside the input folder:

| Output | Contents |
|---|---|
| `<folder>_hsi_threshold_summary.xlsx`, sheet `after_means` | mean H, S, I, R, G, B and accepted pixel count after filtering, in blocks with days (0–6 DAS) as rows and groups as columns |
| same file, sheet `detailed_summary` | per image and channel, before and after filtering: mean, quartiles, pixel counts, rejected fraction |
| `overlay_rejected_magenta/` | each image with the rejected pixels shown in magenta (check these) |
| `accepted_only/` | each image with only the accepted pixels |
| `histograms_*/`, `boxplots_*/` | optional per-image histograms and boxplots of H, S, I, R, G, B |

If no Excel package is installed, the detailed summary is saved as CSV instead.

## Describing this method in a publication

If you use this script, please cite our paper (see [Citation](../../README.md#citation) in the main README).

## License

GPL-3.0-or-later (see LICENSE in the repository root).
