#!/usr/bin/env python3
# Copyright (C) 2026 Raymond Ching-Min Lin
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Capture top-view tray photos with an IMX582 48 MP USB (UVC) camera on macOS at fixed camera settings.

Camera controls (white balance, exposure, focus, ...) are set through the open-source command-line tool
uvc-util (https://github.com/jtfrey/uvc-util); the photo is taken with ffmpeg (avfoundation).
This script only automates those two tools; it does not talk to the camera over USB itself.

Examples
  python3 uvc48mp_capture.py --exp 261128 0mM_1_0DAS                    # one photo, WB 6500 K
  python3 uvc48mp_capture.py --exp 261128 tt18_2mM_3_1DAS               # treatment names may contain "_"
  python3 uvc48mp_capture.py --exp 261128 --wb 4000,6500,9000 2mM_3_1DAS # WB series, one photo per WB
"""
import argparse, os, shutil, subprocess, sys, time
from datetime import datetime
from pathlib import Path

VIDPID = "0x2757:0x1303"          # USB vendor:product ID of the 48 MP UVC camera
CAMERA_NAME = "FicVideo"          # name of the camera in macOS avfoundation (ffmpeg -f avfoundation -list_devices true -i "")
WIDTH, HEIGHT, FPS = 8000, 6000, 15
SETTLE_S = 2                      # seconds to wait after setting the controls, before capturing

# Fixed camera settings
# White balance is set per photo from --wb (default 6500 K).
SETTINGS = {
    "BRIGHTNESS": 32, "CONTRAST": 35, "SATURATION": 32, "HUE": 32,
    "AUTO_WB": 0, "GAMMA": 32, "GAIN": 0, "POWERLINE": 0,
    "SHARPNESS": 32, "EXPOSURE_MODE": 1, "EXPOSURE": 170,
    "AUTO_FOCUS": 0, "FOCUS": 70,
}


def find_uvc(explicit=None):
    """uvc-util location, in this order: --uvc-util, environment variable UVC_UTIL, PATH, ./uvc-util/src/uvc-util next to this script."""
    candidates = [explicit, os.environ.get("UVC_UTIL"), shutil.which("uvc-util"),
                  str(Path(__file__).resolve().parent / "uvc-util" / "src" / "uvc-util")]
    for p in candidates:
        if p and Path(p).is_file() and os.access(p, os.X_OK):
            return str(p)
    raise RuntimeError("uvc-util not found. Build it (see README.md), then put it on your PATH, set UVC_UTIL=/path/to/uvc-util, "
                       "or pass --uvc-util /path/to/uvc-util.")


def find_ffmpeg():
    for p in [shutil.which("ffmpeg"), "/opt/homebrew/bin/ffmpeg", "/opt/homebrew/opt/ffmpeg/bin/ffmpeg", "/usr/local/bin/ffmpeg"]:
        if p and Path(p).exists():
            return str(p)
    raise RuntimeError("ffmpeg not found (install with: brew install ffmpeg)")


def run(cmd):
    return subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def setc(uvc, control, value):
    r = run([uvc, "-V", VIDPID, "-s", f"{control}={value}"])
    if r.returncode != 0:
        raise RuntimeError(f"Failed to set {control}={value}\n{r.stdout}\n{r.stderr}")


def verify_camera(uvc):
    r = run([uvc, "--list-devices"])
    if VIDPID.lower() not in ((r.stdout or "") + (r.stderr or "")).lower():
        raise RuntimeError(f"IMX582 camera ({VIDPID}) not detected by uvc-util")


def parse_sample(x):
    """<treatment>_<tray>_<n>DAS; the treatment may itself contain '_' (e.g. tt18_2mM_3_1DAS -> treatment tt18_2mM, tray 3)."""
    p = x.strip().split("_")
    if len(p) < 3 or not p[-1].endswith("DAS") or not p[-1][:-3].isdigit() or not all(p):
        raise ValueError("Use the format <treatment>_<tray>_<n>DAS, e.g. 0mM_1_0DAS or tt18_2mM_3_1DAS")
    return "_".join(p[:-2]), p[-2], p[-1]


def apply_settings(uvc, wb):
    s = SETTINGS
    setc(uvc, "auto-white-balance-temp", s["AUTO_WB"])
    setc(uvc, "white-balance-temp", wb)
    setc(uvc, "auto-exposure-mode", s["EXPOSURE_MODE"])
    setc(uvc, "exposure-time-abs", s["EXPOSURE"])
    setc(uvc, "auto-focus", s["AUTO_FOCUS"])
    setc(uvc, "focus-abs", s["FOCUS"])
    for ctl, key in [("brightness", "BRIGHTNESS"), ("contrast", "CONTRAST"), ("saturation", "SATURATION"), ("hue", "HUE"),
                     ("gamma", "GAMMA"), ("gain", "GAIN"), ("power-line-frequency", "POWERLINE"), ("sharpness", "SHARPNESS")]:
        setc(uvc, ctl, s[key])


def capture(ffmpeg, outfile):
    r = run([ffmpeg, "-hide_banner", "-loglevel", "warning", "-y", "-f", "avfoundation", "-framerate", str(FPS),
             "-video_size", f"{WIDTH}x{HEIGHT}", "-i", f"{CAMERA_NAME}:none", "-frames:v", "1", "-q:v", "2", "-update", "1", str(outfile)])
    if r.returncode != 0:
        raise RuntimeError(f"Capture failed\n{r.stderr}")


def main():
    ap = argparse.ArgumentParser(description="IMX582 48 MP UVC capture at fixed settings (macOS).")
    ap.add_argument("sample", nargs="?", help="<treatment>_<tray>_<n>DAS, e.g. 0mM_1_0DAS")
    ap.add_argument("--exp", required=True, help="experiment ID used as the file-name prefix, e.g. 261128 (sowing date)")
    ap.add_argument("--wb", default="6500", help="white balance in K; one value or a comma list for a WB series, e.g. 4000,6500,9000 (default 6500)")
    ap.add_argument("--out", default="~/Desktop", help="output folder (default ~/Desktop)")
    ap.add_argument("--uvc-util", dest="uvc_util", help="path to the uvc-util executable (otherwise UVC_UTIL, PATH, ./uvc-util/src/uvc-util)")
    a = ap.parse_args()
    wbs = [int(w) for w in a.wb.split(",") if w.strip()]
    uvc, ffmpeg = find_uvc(a.uvc_util), find_ffmpeg()
    verify_camera(uvc)
    treatment, tray, das = parse_sample(a.sample or input("Sample name (e.g. 0mM_1_0DAS): "))
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    series = len(wbs) > 1
    folder = Path(a.out).expanduser() / f"{a.exp}_{treatment}_{tray}_IMX582_{'WBseries_' if series else ''}{das}_{stamp}"
    folder.mkdir(parents=True, exist_ok=False)
    print(f"Output folder: {folder}")
    for wb in wbs:
        print(f"Applying WB = {wb} K ...")
        apply_settings(uvc, wb)
        time.sleep(SETTLE_S)
        outfile = folder / (f"{a.exp}_{treatment}_{tray}_IMX582_WB{wb}_{das}.jpg" if series else f"{a.exp}_{treatment}_{tray}_IMX582_{das}.jpg")
        capture(ffmpeg, outfile)
        print(f"Saved: {outfile.name}")
    print("Done.")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr); sys.exit(1)
