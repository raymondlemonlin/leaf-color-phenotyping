# IMX582 48 MP UVC camera capture

Python script that takes top-view tray photos at fixed camera settings with a 48 MP USB camera connected to a macOS computer, for leaf color phenotyping. It can take a single photo (white balance 6500 K) or a white-balance series (e.g. 4000, 6500 and 9000 K) with all other settings unchanged.

## How it works

The script automates two existing tools:

1. **uvc-util** sets the camera controls (white balance, exposure, focus, gain, ...) through standard USB Video Class (UVC) controls, e.g.
   `uvc-util -V 0x2757:0x1303 -s white-balance-temp=6500`
2. **ffmpeg** takes one 8000 x 6000 frame from the camera (macOS `avfoundation`) and saves it as JPEG.

For every photo, the script applies all settings with uvc-util, waits 2 s for the camera to settle and then captures.

## Requirements

- A Mac (macOS; uvc-util and the `avfoundation` capture are macOS only)
- 48 MP UVC camera (USB vendor:product ID `0x2757:0x1303`; it appears in macOS as "FicVideo")
- Python 3 (standard library only, no packages to install)
- ffmpeg: `brew install ffmpeg` ([Homebrew](https://brew.sh))
- uvc-util by Jeffrey Frey: <https://github.com/jtfrey/uvc-util> (built from source, see below)

## Installing uvc-util

uvc-util is an open-source command-line tool for macOS that reads and sets UVC camera controls over USB. Build it once:

```
xcode-select --install          # Apple command-line tools (compiler), only needed once
git clone https://github.com/jtfrey/uvc-util.git
cd uvc-util/src
gcc -o uvc-util -framework IOKit -framework Foundation \
    uvc-util.m UVCController.m UVCType.m UVCValue.m
```

Check that it sees the camera (plug the camera in first):

```
./uvc-util --list-devices
```

The 48 MP UVC camera should be listed with `0x2757:0x1303`.

The script finds uvc-util in this order:
1. `--uvc-util /path/to/uvc-util`
2. the environment variable `UVC_UTIL` (e.g. `export UVC_UTIL=~/uvc-util/src/uvc-util`)
3. your `PATH` (e.g. `sudo cp uvc-util /usr/local/bin/`)
4. `uvc-util/src/uvc-util` in the same folder as the script (clone uvc-util next to the script)

## Usage

```
python3 uvc48mp_capture.py --exp 261128 0mM_1_0DAS
python3 uvc48mp_capture.py --exp 261128 --wb 4000,6500,9000 2mM_3_1DAS
python3 uvc48mp_capture.py --exp 261128 --out ~/photos tt18_2mM_3_1DAS
```

| Option | Meaning |
|---|---|
| `sample` | `<treatment>_<tray>_<n>DAS`, e.g. `0mM_1_0DAS`. The treatment may contain `_` (`tt18_2mM_3_1DAS` = treatment `tt18_2mM`, tray 3). If left out, the script asks for it. |
| `--exp` | Experiment ID, used as the file-name prefix (we use the sowing date, e.g. `261128`). Required. |
| `--wb` | White balance in K: one value (default `6500`) or a comma-separated list for a WB series. |
| `--out` | Output folder (default `~/Desktop`). |
| `--uvc-util` | Path to the uvc-util executable, if it is not found automatically. |

## Output

One new folder per run (the time stamp keeps runs apart):

```
261128_0mM_1_IMX582_0DAS_20261213_101500/
    261128_0mM_1_IMX582_0DAS.jpg
261128_2mM_3_IMX582_WBseries_1DAS_20261213_102000/
    261128_2mM_3_IMX582_WB4000_1DAS.jpg
    261128_2mM_3_IMX582_WB6500_1DAS.jpg
    261128_2mM_3_IMX582_WB9000_1DAS.jpg
```

Images are 8000 x 6000 px JPEG (ffmpeg quality `-q:v 2`).

## Camera settings

All automatic functions are off; every photo is taken with these values:

| Control | Value | | Control | Value |
|---|---|---|---|---|
| Auto white balance | off | | White balance | 6500 K (or `--wb`) |
| Exposure mode | manual (1) | | Exposure | 170 |
| Gain | 0 | | Power-line frequency | 0 |
| Auto focus | off | | Focus | 70 |
| Brightness | 32 | | Contrast | 35 |
| Saturation | 32 | | Hue | 32 |
| Gamma | 32 | | Sharpness | 32 |

Exposure 170 and focus 70 were chosen for our setup: camera around 18 cm above the tray, lighting provided by white LED panels. Check both again if the camera height or the lighting changes. The values are set in `SETTINGS` at the top of the script.

## Describing this method in a publication

If you use this script, please cite our paper (see [Citation](../../README.md#citation) in the main README) and credit uvc-util. Example text:

> A custom Python script automated image acquisition and camera-parameter adjustment by calling the open-source uvc-util command-line utility (J. Frey, https://github.com/jtfrey/uvc-util) to access standard UVC camera controls; images were captured with ffmpeg.

## License

GPL-3.0-or-later (see LICENSE in the repository root). uvc-util is a separate project with its own license and is not included here.
