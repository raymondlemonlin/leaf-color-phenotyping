# Pixel capture app (Android)

Android app (Kotlin, Jetpack Compose, Camera2 API) that takes leaf photos on a Google Pixel 4a (5G) at fixed camera settings for leaf color phenotyping. It was used to compare imaging devices in our study.

## What it does

- Applies one fixed preset ("pixel presaved param") when the camera starts. Tap **pixel presaved param** to re-apply it (this also turns the torch off).
- **Capture Current Settings** saves one full-resolution JPEG and one `_settings.json` file.
- Before each capture the camera focuses once, then the measured focus distance is locked for the photo.
- Automatic exposure, white balance and focus are all off during the capture.
- A **Torch** button is available; it was off for all images in our study.

## Requirements

- Google Pixel 4a (5G). Other phones need manual sensor control and a 64-point contrast tone curve (`TONEMAP_MODE_CONTRAST_CURVE`); the app shows a message if these are not supported. Colors from other phones are not comparable without re-calibration.
- Android 10 (API 29) or later
- Android Studio with Android Gradle Plugin 9.4 support (the project uses Gradle 9.6.0, Android Gradle Plugin 9.4.1 and Kotlin 2.2.10; the Gradle wrapper downloads the matching Gradle version automatically)

## Build and install

1. In Android Studio, choose **File > Open** and select this `android_app` folder. Wait for Gradle sync to finish.
2. On the phone, enable *Developer options* and *USB debugging*, then connect it to the computer.
3. Select the phone as the run target and press **Run**.
4. Allow camera access when the app asks.

## Output

Images are saved in `Documents/DiscoverPlants/PixelPresaved/` on the phone:

```
DiscoverPlants_P_G15_B105_20261213_101500_123.jpg
DiscoverPlants_P_G15_B105_20261213_101500_123_settings.json
```

`_P_G15_B105` is the name of the preset (tone curve with power 1/1.5, blue gain 1.046). The JSON file records the requested settings, the device readback (ISO, exposure time, color gains, focus distance), the Android version and whether the autofocus fallback was used.

## Fixed settings

| Setting | Value |
|---|---|
| Control mode, auto exposure, auto white balance, autofocus (during capture) | off |
| ISO | 90 |
| Exposure time | 8,547,008 ns (1/117 s) |
| Frame duration | 33,333,333 ns |
| Color-correction gains (R, G even, G odd, B) | 2.571, 1, 1, 1.046 |
| Color-correction transform | identity matrix |
| Tone curve | 64-point contrast curve, y = x^(1/1.5) |
| Noise reduction, edge enhancement | off |
| Lens shading correction | high quality |
| Focus | autofocus once before each capture, then locked (fallback 2.96 diopters after a 3 s timeout, recorded in the JSON) |
| Image | JPEG, 4032 x 3024 px, quality 100 |

The settings are defined in `app/src/main/java/com/example/discoverplants/MainActivity.kt` (`preset` and `applyScientificRequest`).

## Project structure

| Path | Contents |
|---|---|
| `app/src/main/java/com/example/discoverplants/MainActivity.kt` | camera control, fixed preset, user interface, JPEG + JSON saving |
| `app/src/main/java/com/example/discoverplants/ui/theme/` | app colors and theme (Android Studio template) |
| `app/src/main/AndroidManifest.xml` | camera permission, app registration |
| `app/src/main/res/` | app name, icons, theme resources |
| `app/build.gradle.kts`, `build.gradle.kts`, `settings.gradle.kts`, `gradle/` | build configuration |
| `gradlew`, `gradlew.bat` | Gradle wrapper |

## Describing this method in a publication

If you use this app, please cite our paper (see [Citation](../../README.md#citation) in the main README).

## License

GPL-3.0-or-later (see LICENSE in the repository root).
