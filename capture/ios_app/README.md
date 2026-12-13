# iPhone capture app (iOS)

iOS app (Swift, SwiftUI, AVFoundation) that takes leaf photos on an iPhone 11 at fixed camera settings for leaf color phenotyping. It was used for the portable phenotyping system in our study (iPhone 11 with two white LED fill lights).

## What it does

- Uses the rear wide-angle camera with manual exposure and locked white balance.
- The built-in preset **WB65** is applied when the app starts: ISO 90, shutter 1/117 s, white balance 6500 K, tint 24, torch off. Tap **WB65** to re-apply it.
- **Capture Current Settings** saves one PNG image and one `_settings.json` file.
- A movable square guide (POS button, 3 stored positions) helps place the target leaf at the same position each day. The guide is shown on screen only and is not saved in the image.
- Manual sliders for ISO, shutter, white balance and tint are available, but all images in our study were taken with WB65.

## Image path

The saved image is a processed live camera frame (32-bit BGRA video output of a `.photo` session), rotated to portrait and center-cropped to 3:4, saved as PNG. On the iPhone 11 the image is 1128 x 1504 px. Focus is continuous autofocus. The JSON file records the requested settings and the device readback (ISO, exposure time, white-balance gains) at the moment of saving.

## Requirements

- iPhone 11 (other iPhones may work but were not tested; check the settings and image size on your device)
- iOS 17.5 or later
- Xcode 15.4 or later on a Mac
- An Apple ID or Apple Developer account to sign the app for your own iPhone

## Build and install

1. Open `DiscoverPlants.xcodeproj` in Xcode.
2. Select the **DiscoverPlants** target. Under *Signing & Capabilities*, select your own **Team** and change the **Bundle Identifier** (`com.raymondapp.DiscoverPlants`) to a unique one, e.g. `org.yourlab.discoverplants`.
3. Connect the iPhone, select it as the run destination and press **Run**.

The camera permission text (`NSCameraUsageDescription`) and `LSSupportsOpeningDocumentsInPlace` are set in the target's build settings, and `UIFileSharingEnabled` in `DiscoverPlants/Info.plist`. Together they make the saved images visible in the **Files** app (On My iPhone > DiscoverPlants).

## Output

```
DiscoverPlant_WB65_20261213_101500_123.png
DiscoverPlant_WB65_20261213_101500_123_settings.json
```

`WB65` in the name means the image was taken with the WB65 preset; otherwise the name contains `Current`.

## Fixed settings (WB65)

| Setting | Value |
|---|---|
| Camera | rear wide-angle |
| ISO | 90 |
| Shutter | 1/117 s |
| White balance | 6500 K, tint 24 (locked) |
| Torch | off |
| Focus | continuous autofocus |
| Image | processed live frame, 3:4 center crop, PNG (1128 x 1504 px on iPhone 11) |

## Project structure

`DiscoverPlants.xcodeproj` is the Xcode project; the app source is in `DiscoverPlants/`.

| File | Contents |
|---|---|
| `DiscoverPlantsApp.swift` | app entry point, data container for stored presets |
| `ContentView.swift` | user interface, guide square |
| `CameraManager.swift` | camera session, fixed settings, PNG + JSON saving |
| `CameraPreview.swift` | live camera preview |
| `CameraPreset.swift` | data model for stored presets |
| `Info.plist`, `Assets.xcassets`, `Preview Content` | file-sharing setting, app icon and colors, preview assets |

## Describing this method in a publication

If you use this app, please cite our paper (see [Citation](../../README.md#citation) in the main README).

## License

GPL-3.0-or-later (see LICENSE in the repository root).
