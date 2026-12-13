// Copyright (C) 2026 Raymond Ching-Min Lin
// SPDX-License-Identifier: GPL-3.0-or-later

package com.example.discoverplants

import android.Manifest
import android.app.Activity
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.ImageFormat
import android.graphics.Matrix
import android.hardware.camera2.CameraCaptureSession
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraDevice
import android.hardware.camera2.CameraManager
import android.hardware.camera2.CameraMetadata
import android.hardware.camera2.CaptureFailure
import android.hardware.camera2.CaptureRequest
import android.hardware.camera2.CaptureResult
import android.hardware.camera2.TotalCaptureResult
import android.hardware.camera2.params.ColorSpaceTransform
import android.hardware.camera2.params.RggbChannelVector
import android.hardware.camera2.params.TonemapCurve
import android.media.Image as MediaImage
import android.media.ImageReader
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.provider.MediaStore
import android.util.Range
import android.util.Size
import android.view.Surface
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.LinkedHashMap
import java.util.Locale
import kotlin.math.abs
import kotlin.math.pow
import kotlin.math.round
import kotlin.math.roundToInt

class MainActivity : ComponentActivity() {

    private lateinit var camera: PixelScientificCamera

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        camera = PixelScientificCamera(
            activity = this,
            onStatus = { text ->
                runOnUiThread { AppState.status.value = text }
            },
            onPreview = { bitmap ->
                runOnUiThread { AppState.preview.value = bitmap }
            },
            onProgress = { text ->
                runOnUiThread { AppState.progress.value = text }
            },
            onCapabilityText = { text ->
                runOnUiThread { AppState.capabilities.value = text }
            },
            onFocusDistance = { distance ->
                runOnUiThread { AppState.focusDistance.value = distance }
            }
        )

        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    PixelScientificScreen(camera)
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        if (::camera.isInitialized) camera.resumeIfPossible()
    }

    override fun onPause() {
        if (::camera.isInitialized) camera.closeCamera()
        super.onPause()
    }
}

private object AppState {
    val status = mutableStateOf("Preparing Pixel camera...")
    val progress = mutableStateOf("")
    val capabilities = mutableStateOf("")
    val preview = mutableStateOf<Bitmap?>(null)
    val focusDistance = mutableStateOf<Float?>(null)
    val capturing = mutableStateOf(false)
    val torch = mutableStateOf(false)
    val ready = mutableStateOf(false)
}

@Composable
private fun PixelScientificScreen(camera: PixelScientificCamera) {

    var hasPermission by remember {
        mutableStateOf(
            ContextCompat.checkSelfPermission(
                camera.activity,
                Manifest.permission.CAMERA
            ) == PackageManager.PERMISSION_GRANTED
        )
    }

    val torchOn by AppState.torch
    val ready by AppState.ready

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        hasPermission = granted
        if (granted) camera.openCameraIfReady()
        else AppState.status.value = "Camera permission denied."
    }

    LaunchedEffect(Unit) {
        if (!hasPermission) permissionLauncher.launch(Manifest.permission.CAMERA)
        else camera.openCameraIfReady()
    }

    val preview by AppState.preview
    val status by AppState.status
    val progress by AppState.progress
    val capabilityText by AppState.capabilities
    val focusDistance by AppState.focusDistance
    val capturing by AppState.capturing

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text(
            "DiscoverPlants — Pixel",
            style = MaterialTheme.typography.headlineSmall
        )

        Text(
            "Camera2 • full-resolution JPEG + settings JSON",
            style = MaterialTheme.typography.bodySmall
        )

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(3f / 4f)
                .background(androidx.compose.ui.graphics.Color.Black),
            contentAlignment = Alignment.Center
        ) {
            if (preview != null) {
                Image(
                    bitmap = preview!!.asImageBitmap(),
                    contentDescription = "Camera preview",
                    modifier = Modifier.fillMaxSize(),
                    contentScale = ContentScale.Crop
                )
            } else {
                Text("Waiting for YUV preview...", color = androidx.compose.ui.graphics.Color.White)
            }
        }

        Button(
            onClick = { camera.applyPreset() },
            enabled = hasPermission && ready && !capturing,
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text("pixel presaved param")
                Text("ISO 90 · 1/117 s · B 1.046", style = MaterialTheme.typography.bodySmall)
            }
        }
        Button(
            onClick = { camera.captureCurrentSettings() },
            enabled = hasPermission && ready && !capturing,
            modifier = Modifier.fillMaxWidth().height(58.dp)
        ) {
            Text(if (capturing) "Capturing…" else "Capture Current Settings")
        }
        if (progress.isNotEmpty()) Text(progress, style = MaterialTheme.typography.titleSmall)
        Text(status, style = MaterialTheme.typography.bodyMedium)

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("Preset details", style = MaterialTheme.typography.titleMedium)
                Text("R/G/G/B: 2.571 / 1 / 1 / 1.046")
                Text("Identity matrix · 64-point x^(1/1.5) curve")
                Text("AE/AWB off · NR/edge off · HQ shading")
                Text("33.333 ms requested frame duration · JPEG quality 100")
                Text("AF once per capture, then locked for the JPEG.")
                Text("Focus: " + (focusDistance?.let { String.format(Locale.US, "%.4f dpt", it) } ?: "not reported yet"))
                Button(onClick = { camera.setTorch(!torchOn) }, enabled = ready && !capturing) {
                    Text(if (torchOn) "Torch ON" else "Torch OFF")
                }
            }
        }

        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(12.dp),
                verticalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                Text("Capability check", style = MaterialTheme.typography.titleMedium)
                Text(capabilityText.ifBlank { "Not available yet." }, style = MaterialTheme.typography.bodySmall)
            }
        }

        Spacer(modifier = Modifier.height(20.dp))
    }
}

private enum class ToneProfile { POWER_G15 }
private enum class ControlProfile { MANUAL }

private data class ScientificSetting(
    val tag: String,
    val tone: ToneProfile,
    val control: ControlProfile,
    val redGain: Float?,
    val greenEvenGain: Float?,
    val greenOddGain: Float?,
    val blueGain: Float?,
    val iso: Int?,
    val exposureTimeNs: Long?
)

private data class PendingCapture(
    val setting: ScientificSetting,
    val relativeFolder: String,
    val completion: (Result<Unit>) -> Unit,
    val captureStartedWallclockMs: Long = System.currentTimeMillis(),
    var result: TotalCaptureResult? = null,
    var jpegBytes: ByteArray? = null,
    var jpegTimestamp: Long? = null
)

class PixelScientificCamera(
    val activity: Activity,
    private val onStatus: (String) -> Unit,
    private val onPreview: (Bitmap) -> Unit,
    private val onProgress: (String) -> Unit,
    private val onCapabilityText: (String) -> Unit,
    private val onFocusDistance: (Float?) -> Unit
) {

    companion object {

        private const val FIRST_SHOT_SETTLE_MS = 500L
        private const val FRAME_DURATION_NS = 33_333_333L
        private const val AF_TIMEOUT_MS = 3000L
        private const val AF_FALLBACK_DPT = 2.96f
        private const val PREVIEW_UI_INTERVAL_NS = 180_000_000L
    }

    private val cameraManager =
        activity.getSystemService(Context.CAMERA_SERVICE) as CameraManager

    private val cameraThread = HandlerThread("PixelScientificCamera").apply { start() }
    private val cameraHandler = Handler(cameraThread.looper)

    // Keep expensive YUV -> RGB conversion off the Camera2 control thread.
    private val imageThread = HandlerThread("PixelScientificImage").apply { start() }
    private val imageHandler = Handler(imageThread.looper)

    private val mainHandler = Handler(Looper.getMainLooper())

    private var cameraId: String? = null
    private var characteristics: CameraCharacteristics? = null
    private var cameraDevice: CameraDevice? = null
    private var session: CameraCaptureSession? = null

    private var yuvReader: ImageReader? = null
    private var jpegReader: ImageReader? = null

    private var yuvSize = Size(1280, 960)
    private var jpegSize = Size(4032, 3024)
    private var yuvCandidates: List<Size> = emptyList()
    private var yuvCandidateIndex = 0
    private val attemptedYuvSizes = mutableListOf<String>()

    private var isoRange: Range<Int>? = null
    private var exposureRange: Range<Long>? = null

    private var hasManualSensor = false
    private var hasManualPost = false
    private var hasRaw = false

    private var toneModes: IntArray = intArrayOf()
    private var noiseModes: IntArray = intArrayOf()
    private var edgeModes: IntArray = intArrayOf()
    private var shadingModes: IntArray = intArrayOf()
    private var maxCurvePoints: Int = 32

    private var latestFocusDistance: Float? = null
    private var lockedFocusDistance: Float? = null
    private var captureAfState: Int? = null
    private var afFailed = false
    private var torchOn = false

    @Volatile
    private var pendingCapture: PendingCapture? = null
    private var previewRunning = false
    private var lastPreviewUiNs = 0L

    private var captureRunning = false
    private var captureGeneration = 0

    private val identityTransform = ColorSpaceTransform(
        intArrayOf(
            1, 1,  0, 1,  0, 1,
            0, 1,  1, 1,  0, 1,
            0, 1,  0, 1,  1, 1
        )
    )

    init {
        chooseCameraAndCapabilities()
    }

    fun openCameraIfReady() {
        if (
            ContextCompat.checkSelfPermission(activity, Manifest.permission.CAMERA)
            == PackageManager.PERMISSION_GRANTED
        ) {
            openCamera()
        }
    }

    fun resumeIfPossible() {
        openCameraIfReady()
    }

    private fun chooseCameraAndCapabilities() {
        try {
            for (id in cameraManager.cameraIdList) {
                val c = cameraManager.getCameraCharacteristics(id)
                if (c.get(CameraCharacteristics.LENS_FACING) != CameraCharacteristics.LENS_FACING_BACK) continue

                val caps = c.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES) ?: intArrayOf()
                val manual = caps.contains(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR)
                val manualPost = caps.contains(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_POST_PROCESSING)
                val raw = caps.contains(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES_RAW)

                if (!manual || !manualPost) continue

                cameraId = id
                characteristics = c
                hasManualSensor = manual
                hasManualPost = manualPost
                hasRaw = raw

                isoRange = c.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE)
                exposureRange = c.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE)

                toneModes = c.get(CameraCharacteristics.TONEMAP_AVAILABLE_TONE_MAP_MODES) ?: intArrayOf()
                maxCurvePoints = (c.get(CameraCharacteristics.TONEMAP_MAX_CURVE_POINTS) ?: 32).coerceAtLeast(2)
                noiseModes = c.get(CameraCharacteristics.NOISE_REDUCTION_AVAILABLE_NOISE_REDUCTION_MODES) ?: intArrayOf()
                edgeModes = c.get(CameraCharacteristics.EDGE_AVAILABLE_EDGE_MODES) ?: intArrayOf()
                shadingModes = c.get(CameraCharacteristics.SHADING_AVAILABLE_MODES) ?: intArrayOf()

                val map = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP)
                val jpegSizes = map?.getOutputSizes(ImageFormat.JPEG) ?: emptyArray()
                val yuvSizes = map?.getOutputSizes(ImageFormat.YUV_420_888) ?: emptyArray()

                jpegSize = jpegSizes.firstOrNull { it.width == 4032 && it.height == 3024 }
                    ?: jpegSizes.maxByOrNull { it.width.toLong() * it.height } ?: jpegSize
                yuvCandidates = buildScientificYuvCandidates(yuvSizes)
                yuvSize = yuvCandidates.firstOrNull() ?: Size(1280, 960)

                mainHandler.post { onCapabilityText(buildCapabilityText()) }
                mainHandler.post {
                    onStatus(
                        "Camera $id selected. JPEG ${jpegSize.width}×${jpegSize.height}, preview YUV ${yuvSize.width}×${yuvSize.height}."
                    )
                }
                return
            }

            mainHandler.post { onStatus("No suitable rear MANUAL_SENSOR + MANUAL_POST_PROCESSING camera found.") }
        } catch (e: Exception) {
            mainHandler.post { onStatus("Camera capability query failed: ${e.message}") }
        }
    }

    private fun buildScientificYuvCandidates(sizes: Array<Size>): List<Size> {
        val fourThree = sizes
            .filter {
                abs(it.width.toDouble() / it.height.toDouble() - 4.0 / 3.0) < 0.02
            }
            .distinctBy { "${it.width}x${it.height}" }

        if (fourThree.isEmpty()) {
            return sizes.sortedBy {
                kotlin.math.abs(it.width.toLong() * it.height.toLong() - 1280L * 960L)
            }
        }

        val preferred = mutableListOf<Size>()

        // JPEG only. YUV is only for the live preview and AF,
        // so prefer 1280x960 to reduce camera/CPU load.
        fourThree.firstOrNull { it.width == 1280 && it.height == 960 }?.let {
            preferred.add(it)
        }

        fourThree
            .sortedBy {
                kotlin.math.abs(it.width.toLong() * it.height.toLong() - 1280L * 960L)
            }
            .forEach {
                if (!preferred.contains(it)) preferred.add(it)
            }

        return preferred
    }

    private fun openCamera() {
        val id = cameraId ?: return
        if (cameraDevice != null) return

        if (
            ContextCompat.checkSelfPermission(activity, Manifest.permission.CAMERA)
            != PackageManager.PERMISSION_GRANTED
        ) return

        try {
            cameraManager.openCamera(
                id,
                object : CameraDevice.StateCallback() {
                    override fun onOpened(camera: CameraDevice) {
                        cameraDevice = camera
                        createSession(0)
                    }

                    override fun onDisconnected(camera: CameraDevice) {
                        camera.close()
                        cameraDevice = null
                        mainHandler.post { onStatus("Camera disconnected.") }
                    }

                    override fun onError(camera: CameraDevice, error: Int) {
                        camera.close()
                        cameraDevice = null
                        mainHandler.post { onStatus("Camera error: $error") }
                    }
                },
                cameraHandler
            )
        } catch (e: Exception) {
            mainHandler.post { onStatus("Open camera failed: ${e.message}") }
        }
    }

    private fun createSession(candidateIndex: Int) {
        val device = cameraDevice ?: return
        if (candidateIndex >= yuvCandidates.size) {
            mainHandler.post { onStatus("No preview-YUV + full-resolution JPEG stream combination was accepted.") }
            return
        }

        yuvCandidateIndex = candidateIndex
        yuvSize = yuvCandidates[candidateIndex]
        attemptedYuvSizes.add("${yuvSize.width}x${yuvSize.height}")

        session?.close()
        session = null
        yuvReader?.close()
        jpegReader?.close()

        yuvReader = ImageReader.newInstance(
            yuvSize.width,
            yuvSize.height,
            ImageFormat.YUV_420_888,
            4
        )
        jpegReader = ImageReader.newInstance(
            jpegSize.width,
            jpegSize.height,
            ImageFormat.JPEG,
            3
        )

        yuvReader!!.setOnImageAvailableListener(
            { reader -> handleYuv(reader) },
            imageHandler
        )
        jpegReader!!.setOnImageAvailableListener(
            { reader -> handleJpeg(reader) },
            cameraHandler
        )

        try {
            device.createCaptureSession(
                listOf(yuvReader!!.surface, jpegReader!!.surface),
                object : CameraCaptureSession.StateCallback() {
                    override fun onConfigured(captureSession: CameraCaptureSession) {
                        session = captureSession
                        mainHandler.post {
                            onStatus(
                                "Session accepted: preview YUV ${yuvSize.width}×${yuvSize.height}, " +
                                        "full JPEG ${jpegSize.width}×${jpegSize.height}."
                            )
                            onCapabilityText(buildCapabilityText())
                        }
                        startPreview()
                    }

                    override fun onConfigureFailed(captureSession: CameraCaptureSession) {
                        captureSession.close()
                        mainHandler.post {
                            onStatus(
                                "Preview YUV ${yuvSize.width}×${yuvSize.height} rejected; " +
                                        "trying the next supported 4:3 preview size..."
                            )
                        }
                        cameraHandler.postDelayed(
                            { createSession(candidateIndex + 1) },
                            150L
                        )
                    }
                },
                cameraHandler
            )
        } catch (e: Exception) {
            mainHandler.post {
                onStatus(
                    "Preview YUV ${yuvSize.width}×${yuvSize.height} session error: " +
                            "${e.message}; trying next size..."
                )
            }
            cameraHandler.postDelayed(
                { createSession(candidateIndex + 1) },
                150L
            )
        }
    }

    private fun startPreview() {
        val device = cameraDevice ?: return
        val s = session ?: return
        val yuvSurface = yuvReader?.surface ?: return

        try {
            val builder = device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW)
            builder.addTarget(yuvSurface)

            // Apply the exact preset for live preview, with continuous AF enabled only for framing.
            applyScientificRequest(builder, preset)
            builder.set(CaptureRequest.CONTROL_MODE, CameraMetadata.CONTROL_MODE_AUTO)
            builder.set(CaptureRequest.CONTROL_AF_MODE, CameraMetadata.CONTROL_AF_MODE_CONTINUOUS_PICTURE)

            builder.set(
                CaptureRequest.FLASH_MODE,
                if (torchOn) CameraMetadata.FLASH_MODE_TORCH else CameraMetadata.FLASH_MODE_OFF
            )

            s.setRepeatingRequest(
                builder.build(),
                object : CameraCaptureSession.CaptureCallback() {
                    override fun onCaptureCompleted(
                        session: CameraCaptureSession,
                        request: CaptureRequest,
                        result: TotalCaptureResult
                    ) {
                        latestFocusDistance = result.get(CaptureResult.LENS_FOCUS_DISTANCE)
                        mainHandler.post { onFocusDistance(latestFocusDistance) }
                    }
                },
                cameraHandler
            )

            previewRunning = true
            mainHandler.post { AppState.ready.value = true; onStatus("Preset active. Ready for single JPEG capture.") }
        } catch (e: Exception) {
            previewRunning = false
            mainHandler.post { AppState.ready.value = false; onStatus("Preview failed: ${e.message}") }
        }
    }

    fun applyPreset() {
        cameraHandler.post {
            if (captureRunning) return@post
            torchOn = false
            mainHandler.post { AppState.torch.value = false }
            lockedFocusDistance = null
            startPreview()
        }
    }

    fun setTorch(enabled: Boolean) {
        cameraHandler.post {
            if (captureRunning) return@post
            torchOn = enabled
            mainHandler.post { AppState.torch.value = enabled }
            startPreview()
        }
    }

    fun captureCurrentSettings() {
        cameraHandler.post {
            if (captureRunning || pendingCapture != null) return@post
            if (cameraDevice == null || session == null || !previewRunning) {
                mainHandler.post { onStatus("Camera not ready.") }
                return@post
            }
            if (!validateScientificCapabilities()) return@post
            val generation = ++captureGeneration
            captureRunning = true
            lockedFocusDistance = null
            captureAfState = null
            afFailed = false
            mainHandler.post {
                AppState.capturing.value = true
                onStatus("Running autofocus…")
                onProgress("AF…")
            }
            runAutoFocusOnce {
                if (generation == captureGeneration && captureRunning) {
                    applySettingToPreview(preset)
                    mainHandler.post { onProgress("Capturing JPEG…") }
                    cameraHandler.postDelayed({
                        if (generation == captureGeneration && captureRunning) {
                            captureSetting(preset, "PixelPresaved") { result ->
                                if (generation == captureGeneration) {
                                    captureRunning = false
                                    lockedFocusDistance = null
                                    mainHandler.post {
                                        AppState.capturing.value = false
                                        onProgress("")
                                        onStatus(if (result.isSuccess) "Saved JPEG + JSON: Documents/DiscoverPlants/PixelPresaved" else
                                            "Capture failed: ${result.exceptionOrNull()?.message}")
                                    }
                                }
                            }
                        }
                    }, FIRST_SHOT_SETTLE_MS)
                }
            }
        }
    }

    private fun runAutoFocusOnce(completion: () -> Unit) {
        val device = cameraDevice
        val s = session
        val surface = yuvReader?.surface

        if (device == null || s == null || surface == null) {
            useAfFallback()
            completion()
            return
        }

        val generation = captureGeneration
        var finished = false
        var timeoutRunnable: Runnable? = null

        fun finish(success: Boolean, result: TotalCaptureResult?) {
            if (finished || generation != captureGeneration) return
            finished = true
            timeoutRunnable?.let { cameraHandler.removeCallbacks(it) }

            if (success && result != null) {
                captureAfState = result.get(CaptureResult.CONTROL_AF_STATE)
                val distance = result.get(CaptureResult.LENS_FOCUS_DISTANCE)
                if (distance != null) {
                    lockedFocusDistance = clampFocusDistance(distance)
                    afFailed = false
                    mainHandler.post {
                        onFocusDistance(lockedFocusDistance)
                        onStatus("AF locked at ${String.format(Locale.US, "%.4f", lockedFocusDistance)} diopters.")
                    }
                } else {
                    useAfFallback()
                }
            } else {
                useAfFallback()
            }

            cameraHandler.postDelayed(completion, 100L)
        }

        val callback = object : CameraCaptureSession.CaptureCallback() {
            override fun onCaptureCompleted(
                session: CameraCaptureSession,
                request: CaptureRequest,
                result: TotalCaptureResult
            ) {
                latestFocusDistance = result.get(CaptureResult.LENS_FOCUS_DISTANCE)
                mainHandler.post { onFocusDistance(latestFocusDistance) }
                val state = result.get(CaptureResult.CONTROL_AF_STATE)
                if (state == CameraMetadata.CONTROL_AF_STATE_FOCUSED_LOCKED) {
                    finish(true, result)
                }
            }
        }

        try {
            val repeating = buildAfRequest(device, surface, false)
            s.setRepeatingRequest(repeating, callback, cameraHandler)

            cameraHandler.postDelayed({
                if (!finished) {
                    try {
                        s.capture(buildAfRequest(device, surface, true), callback, cameraHandler)
                    } catch (_: Exception) {
                        finish(false, null)
                    }
                }
            }, 100L)

            timeoutRunnable = Runnable { finish(false, null) }
            cameraHandler.postDelayed(timeoutRunnable!!, AF_TIMEOUT_MS)
        } catch (_: Exception) {
            finish(false, null)
        }
    }

    private fun buildAfRequest(device: CameraDevice, surface: Surface, trigger: Boolean): CaptureRequest {
        val builder = device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW)
        builder.addTarget(surface)
        builder.set(CaptureRequest.CONTROL_MODE, CameraMetadata.CONTROL_MODE_AUTO)
        builder.set(CaptureRequest.CONTROL_AE_MODE, CameraMetadata.CONTROL_AE_MODE_OFF)
        builder.set(CaptureRequest.SENSOR_SENSITIVITY, clampIso(90))
        builder.set(CaptureRequest.SENSOR_EXPOSURE_TIME, clampExposure(8_547_008L))
        builder.set(CaptureRequest.SENSOR_FRAME_DURATION, FRAME_DURATION_NS)
        builder.set(CaptureRequest.CONTROL_AWB_MODE, CameraMetadata.CONTROL_AWB_MODE_OFF)
        builder.set(CaptureRequest.COLOR_CORRECTION_MODE, CameraMetadata.COLOR_CORRECTION_MODE_TRANSFORM_MATRIX)
        // AF uses the original experimentally tested preset imaging conditions.
        builder.set(CaptureRequest.COLOR_CORRECTION_GAINS, RggbChannelVector(2.571f, 1.0f, 1.0f, 1.046f))
        builder.set(CaptureRequest.COLOR_CORRECTION_TRANSFORM, identityTransform)
        setToneCurve(builder, ToneProfile.POWER_G15)
        applyScientificProcessing(builder)
        builder.set(CaptureRequest.CONTROL_AF_MODE, CameraMetadata.CONTROL_AF_MODE_AUTO)
        builder.set(
            CaptureRequest.CONTROL_AF_TRIGGER,
            if (trigger) CameraMetadata.CONTROL_AF_TRIGGER_START else CameraMetadata.CONTROL_AF_TRIGGER_IDLE
        )
        builder.set(CaptureRequest.FLASH_MODE, if (torchOn) CameraMetadata.FLASH_MODE_TORCH else CameraMetadata.FLASH_MODE_OFF)
        return builder.build()
    }

    private fun useAfFallback() {
        afFailed = true
        captureAfState = null
        lockedFocusDistance = clampFocusDistance(AF_FALLBACK_DPT)
        mainHandler.post {
            onFocusDistance(lockedFocusDistance)
            onStatus("AF timeout; using fallback ${String.format(Locale.US, "%.4f", lockedFocusDistance)} diopters.")
        }
    }

    private fun clampFocusDistance(value: Float): Float {
        val max = characteristics?.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE) ?: value
        return if (max > 0f) value.coerceIn(0f, max) else 0f
    }

    private fun applySettingToPreview(setting: ScientificSetting) {
        if (setting.control != ControlProfile.MANUAL) return
        val device = cameraDevice ?: return
        val s = session ?: return
        val yuvSurface = yuvReader?.surface ?: return

        try {
            val builder = device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW)
            builder.addTarget(yuvSurface)
            applyScientificRequest(builder, setting)
            s.setRepeatingRequest(builder.build(), null, cameraHandler)
            previewRunning = true
        } catch (e: Exception) {
            mainHandler.post { onStatus("Could not apply ${setting.tag} to preview: ${e.message}") }
        }
    }

    private fun captureSetting(
        setting: ScientificSetting,
        folder: String,
        completion: (Result<Unit>) -> Unit
    ) {
        val device = cameraDevice
            ?: return completion(Result.failure(IllegalStateException("Camera not open.")))
        val s = session
            ?: return completion(Result.failure(IllegalStateException("Capture session not ready.")))
        val jpegSurface = jpegReader?.surface
            ?: return completion(Result.failure(IllegalStateException("JPEG reader not ready.")))

        if (pendingCapture != null) {
            completion(Result.failure(IllegalStateException("Another capture is pending.")))
            return
        }

        pendingCapture = PendingCapture(
            setting = setting,
            relativeFolder = folder,
            completion = completion
        )

        val thisCapture = pendingCapture
        cameraHandler.postDelayed({
            if (pendingCapture === thisCapture && thisCapture != null) {
                failPendingCapture(IllegalStateException("Timed out waiting for JPEG and capture result."))
            }
        }, 10_000L)

        try {
            s.stopRepeating()
            previewRunning = false

            val builder = device.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE)
            builder.addTarget(jpegSurface)

            applyScientificRequest(builder, setting)

            builder.set(CaptureRequest.JPEG_ORIENTATION, jpegOrientation())
            builder.set(CaptureRequest.JPEG_QUALITY, 100.toByte())

            s.capture(
                builder.build(),
                object : CameraCaptureSession.CaptureCallback() {
                    override fun onCaptureCompleted(
                        session: CameraCaptureSession,
                        request: CaptureRequest,
                        result: TotalCaptureResult
                    ) {
                        if (pendingCapture !== thisCapture) return
                        pendingCapture?.result = result
                        tryFinalizePendingCapture()
                    }

                    override fun onCaptureFailed(
                        session: CameraCaptureSession,
                        request: CaptureRequest,
                        failure: CaptureFailure
                    ) {
                        if (pendingCapture !== thisCapture) return
                        failPendingCapture(
                            IllegalStateException(
                                "Camera2 capture failed, reason=${failure.reason}"
                            )
                        )
                    }
                },
                cameraHandler
            )
        } catch (e: Exception) {
            failPendingCapture(e)
        }
    }

    private fun applyScientificRequest(builder: CaptureRequest.Builder, setting: ScientificSetting) {
        builder.set(CaptureRequest.CONTROL_MODE, CameraMetadata.CONTROL_MODE_OFF)
        builder.set(CaptureRequest.CONTROL_AE_MODE, CameraMetadata.CONTROL_AE_MODE_OFF)
        builder.set(CaptureRequest.CONTROL_AWB_MODE, CameraMetadata.CONTROL_AWB_MODE_OFF)
        builder.set(CaptureRequest.CONTROL_AF_MODE, CameraMetadata.CONTROL_AF_MODE_OFF)
        setting.iso?.let { builder.set(CaptureRequest.SENSOR_SENSITIVITY, clampIso(it)) }
        setting.exposureTimeNs?.let { builder.set(CaptureRequest.SENSOR_EXPOSURE_TIME, clampExposure(it)) }
        builder.set(CaptureRequest.SENSOR_FRAME_DURATION, FRAME_DURATION_NS)
        lockedFocusDistance?.let { builder.set(CaptureRequest.LENS_FOCUS_DISTANCE, it) }
        applyFixedColor(builder, setting)
        setToneCurve(builder, setting.tone)
        applyScientificProcessing(builder)
        builder.set(CaptureRequest.FLASH_MODE, if (torchOn) CameraMetadata.FLASH_MODE_TORCH else CameraMetadata.FLASH_MODE_OFF)
    }

    private fun applyFixedColor(builder: CaptureRequest.Builder, setting: ScientificSetting) {
        val r = setting.redGain ?: return
        val g1 = setting.greenEvenGain ?: return
        val g2 = setting.greenOddGain ?: return
        val b = setting.blueGain ?: return
        builder.set(CaptureRequest.COLOR_CORRECTION_MODE, CameraMetadata.COLOR_CORRECTION_MODE_TRANSFORM_MATRIX)
        builder.set(CaptureRequest.COLOR_CORRECTION_GAINS, RggbChannelVector(r, g1, g2, b))
        builder.set(CaptureRequest.COLOR_CORRECTION_TRANSFORM, identityTransform)
    }

    private fun applyScientificProcessing(builder: CaptureRequest.Builder) {
        if (noiseModes.contains(CameraMetadata.NOISE_REDUCTION_MODE_OFF)) {
            builder.set(CaptureRequest.NOISE_REDUCTION_MODE, CameraMetadata.NOISE_REDUCTION_MODE_OFF)
        }
        if (edgeModes.contains(CameraMetadata.EDGE_MODE_OFF)) {
            builder.set(CaptureRequest.EDGE_MODE, CameraMetadata.EDGE_MODE_OFF)
        }
        if (shadingModes.contains(CameraMetadata.SHADING_MODE_HIGH_QUALITY)) {
            builder.set(CaptureRequest.SHADING_MODE, CameraMetadata.SHADING_MODE_HIGH_QUALITY)
        }
    }

    // Fixed built-in preset (no other acquisition settings).
    private val preset = ScientificSetting(
        tag = "_P_G15_B105",
        tone = ToneProfile.POWER_G15,
        control = ControlProfile.MANUAL,
        redGain = 2.571f,
        greenEvenGain = 1.000f,
        greenOddGain = 1.000f,
        blueGain = 1.046f,
        iso = 90,
        exposureTimeNs = 8_547_008L
    )

    private fun toneName(tone: ToneProfile): String = "x^(1/1.5)"

    private fun validateScientificCapabilities(): Boolean {
        if (!hasManualSensor || !hasManualPost) {
            mainHandler.post {
                onStatus(
                    "Need MANUAL_SENSOR + MANUAL_POST_PROCESSING. " +
                            "Capture not started."
                )
            }
            return false
        }

        if (!toneModes.contains(CameraMetadata.TONEMAP_MODE_CONTRAST_CURVE)) {
            mainHandler.post {
                onStatus(
                    "CONTRAST_CURVE tone mapping is not supported. " +
                            "Capture not started."
                )
            }
            return false
        }

        if (maxCurvePoints < 64) {
            mainHandler.post {
                onStatus(
                    "This preset requires 64 tone-curve points; " +
                            "device reports $maxCurvePoints."
                )
            }
            return false
        }

        return true
    }

    private fun setToneCurve(builder: CaptureRequest.Builder, tone: ToneProfile) {
        builder.set(CaptureRequest.TONEMAP_MODE, CameraMetadata.TONEMAP_MODE_CONTRAST_CURVE)
        builder.set(CaptureRequest.TONEMAP_CURVE, buildToneCurve(tone))
    }

    private fun buildToneCurve(tone: ToneProfile): TonemapCurve {
        val pairs = toneCurvePoints(tone)
        val points = FloatArray(pairs.size * 2)
        pairs.forEachIndexed { index, pair ->
            points[index * 2] = pair.first.toFloat()
            points[index * 2 + 1] = pair.second.toFloat()
        }
        return TonemapCurve(points, points, points)
    }

    private fun toneCurvePoints(tone: ToneProfile): List<Pair<Double, Double>> {
        return (0 until 64).map { i ->
            val x = i.toDouble() / 63.0
            Pair(round6(x), round6(x.pow(1.0 / 1.5)))
        }
    }

    private fun round6(value: Double): Double = round(value * 1_000_000.0) / 1_000_000.0

    private fun handleYuv(reader: ImageReader) {
        val image = reader.acquireLatestImage() ?: return

        try {
            val now = System.nanoTime()
            if (now - lastPreviewUiNs <= PREVIEW_UI_INTERVAL_NS) {
                return
            }
            lastPreviewUiNs = now

            // YUV is preview-only. No PNG is produced.
            val bitmap = yuv420ToPreviewBitmap(image, 1280, 960)
            val oriented = rotateBitmap(bitmap, jpegOrientation())
            if (oriented !== bitmap) bitmap.recycle()

            mainHandler.post { onPreview(oriented) }
        } catch (_: Exception) {
        } finally {
            image.close()
        }
    }

    private fun handleJpeg(reader: ImageReader) {
        val image = reader.acquireNextImage() ?: return

        try {
            val p = pendingCapture ?: return
            val buffer = image.planes[0].buffer
            val bytes = ByteArray(buffer.remaining())
            buffer.get(bytes)
            p.jpegBytes = bytes
            p.jpegTimestamp = image.timestamp
            tryFinalizePendingCapture()
        } finally {
            image.close()
        }
    }

    private fun tryFinalizePendingCapture() {
        val p = pendingCapture ?: return
        val result = p.result ?: return
        val jpeg = p.jpegBytes ?: return
        val sensorTimestamp = result.get(CaptureResult.SENSOR_TIMESTAMP)
        if (sensorTimestamp != null && p.jpegTimestamp != sensorTimestamp) {
            p.jpegBytes = null
            p.jpegTimestamp = null
            return
        }

        pendingCapture = null

        try {
            saveCaptureFiles(
                setting = p.setting,
                folder = p.relativeFolder,
                result = result,
                jpegBytes = jpeg
            )

            lockedFocusDistance = null
            startPreview()
            p.completion(Result.success(Unit))
        } catch (e: Exception) {
            lockedFocusDistance = null
            startPreview()
            p.completion(Result.failure(e))
        }
    }

    private fun failPendingCapture(error: Throwable) {
        val p = pendingCapture ?: return
        pendingCapture = null
        lockedFocusDistance = null
        startPreview()
        p.completion(Result.failure(error))
    }

    private fun saveCaptureFiles(
        setting: ScientificSetting,
        folder: String,
        result: TotalCaptureResult,
        jpegBytes: ByteArray
    ) {
        val stamp = SimpleDateFormat(
            "yyyyMMdd_HHmmss_SSS",
            Locale.US
        ).format(Date())

        val captureName = setting.tag
        val base = "DiscoverPlants${captureName}_$stamp"
        val relativePath = "Documents/DiscoverPlants/$folder"

        val jpegName = "$base.jpg"
        val jsonName = "${base}_settings.json"

        saveBytes(
            relativePath,
            jpegName,
            "image/jpeg",
            jpegBytes
        )

        val json = buildSettingsJson(
            setting = setting,
            result = result,
            jpegName = jpegName
        )

        saveBytes(
            relativePath,
            jsonName,
            "application/json",
            json.toString(2).toByteArray(Charsets.UTF_8)
        )
    }

    private fun buildSettingsJson(
        setting: ScientificSetting,
        result: TotalCaptureResult,
        jpegName: String
    ): JSONObject {
        val root = JSONObject()

        root.put("device_model", Build.MODEL)
        root.put("android_version", Build.VERSION.RELEASE)
        root.put("api_level", Build.VERSION.SDK_INT)
        root.put("camera_id", cameraId)

        root.put("preset_name", "pixel presaved param")
        root.put("original_setting", setting.tag)
        root.put("capture_name", setting.tag)
        root.put("jpeg_filename", jpegName)
        root.put("jpeg_quality", 100)
        root.put("jpeg_width", jpegSize.width)
        root.put("jpeg_height", jpegSize.height)
        root.put("output", "full-resolution JPEG + settings JSON; no PNG; no DNG")

        root.put("af_failed", afFailed)
        root.put("capture_af_state", captureAfState ?: JSONObject.NULL)
        root.put(
            "locked_focus_distance_dpt",
            lockedFocusDistance ?: JSONObject.NULL
        )

        root.put("capabilities", capabilityJson())

        val requested = JSONObject()
        requested.put("control_profile", setting.control.name)
        requested.put("control_mode", "OFF")
        requested.put("ae_mode", "OFF")
        requested.put("awb_mode", "OFF")
        requested.put("af_mode", "OFF")
        requested.put("iso", setting.iso ?: JSONObject.NULL)
        requested.put(
            "exposure_time_ns",
            setting.exposureTimeNs ?: JSONObject.NULL
        )
        requested.put("frame_duration_ns", FRAME_DURATION_NS)
        requested.put(
            "focus_distance_diopters",
            lockedFocusDistance ?: JSONObject.NULL
        )

        if (
            setting.redGain != null &&
            setting.greenEvenGain != null &&
            setting.greenOddGain != null &&
            setting.blueGain != null
        ) {
            requested.put(
                "gains",
                gainsJson(
                    setting.redGain,
                    setting.greenEvenGain,
                    setting.greenOddGain,
                    setting.blueGain
                )
            )
            requested.put(
                "color_transform",
                identityTransformJson()
            )
        } else {
            requested.put("gains", JSONObject.NULL)
            requested.put("color_transform", JSONObject.NULL)
        }

        requested.put(
            "tone_profile",
            toneName(setting.tone)
        )
        requested.put(
            "requested_tonemap_curve",
            requestedToneCurveJson(setting)
        )
        requested.put("noise_reduction_mode", "OFF")
        requested.put("edge_mode", "OFF")
        requested.put("shading_mode", "HIGH_QUALITY")
        requested.put("torch", torchOn)

        root.put("requested", requested)

        val applied = JSONObject()
        applied.put("control_mode", result.get(CaptureResult.CONTROL_MODE) ?: JSONObject.NULL)
        applied.put("ae_mode", result.get(CaptureResult.CONTROL_AE_MODE) ?: JSONObject.NULL)
        applied.put("awb_mode", result.get(CaptureResult.CONTROL_AWB_MODE) ?: JSONObject.NULL)
        applied.put("af_mode", result.get(CaptureResult.CONTROL_AF_MODE) ?: JSONObject.NULL)

        applied.put(
            "sensor_sensitivity",
            result.get(CaptureResult.SENSOR_SENSITIVITY) ?: JSONObject.NULL
        )
        applied.put(
            "sensor_exposure_time_ns",
            result.get(CaptureResult.SENSOR_EXPOSURE_TIME) ?: JSONObject.NULL
        )
        applied.put(
            "sensor_frame_duration_ns",
            result.get(CaptureResult.SENSOR_FRAME_DURATION) ?: JSONObject.NULL
        )
        applied.put(
            "sensor_timestamp_ns",
            result.get(CaptureResult.SENSOR_TIMESTAMP) ?: JSONObject.NULL
        )
        applied.put(
            "lens_focus_distance",
            result.get(CaptureResult.LENS_FOCUS_DISTANCE) ?: JSONObject.NULL
        )
        applied.put(
            "af_state",
            result.get(CaptureResult.CONTROL_AF_STATE) ?: JSONObject.NULL
        )
        applied.put(
            "ae_state",
            result.get(CaptureResult.CONTROL_AE_STATE) ?: JSONObject.NULL
        )
        applied.put(
            "awb_state",
            result.get(CaptureResult.CONTROL_AWB_STATE) ?: JSONObject.NULL
        )
        applied.put(
            "color_correction_gains",
            result.get(CaptureResult.COLOR_CORRECTION_GAINS)?.let {
                gainsJson(
                    it.red,
                    it.greenEven,
                    it.greenOdd,
                    it.blue
                )
            } ?: JSONObject.NULL
        )
        applied.put(
            "color_correction_transform",
            result.get(CaptureResult.COLOR_CORRECTION_TRANSFORM)?.let {
                transformJson(it)
            } ?: JSONObject.NULL
        )
        applied.put(
            "tonemap_mode",
            toneMapModeName(
                result.get(CaptureResult.TONEMAP_MODE)
            )
        )
        applied.put(
            "tonemap_curve",
            result.get(CaptureResult.TONEMAP_CURVE)?.let {
                tonemapCurveJson(it)
            } ?: JSONObject.NULL
        )
        applied.put(
            "noise_reduction_mode",
            result.get(CaptureResult.NOISE_REDUCTION_MODE) ?: JSONObject.NULL
        )
        applied.put(
            "edge_mode",
            result.get(CaptureResult.EDGE_MODE) ?: JSONObject.NULL
        )
        applied.put(
            "shading_mode",
            result.get(CaptureResult.SHADING_MODE) ?: JSONObject.NULL
        )

        root.put("applied", applied)

        return root
    }

    private fun capabilityJson(): JSONObject {
        val obj = JSONObject()
        obj.put("MANUAL_SENSOR", hasManualSensor)
        obj.put("MANUAL_POST_PROCESSING", hasManualPost)
        obj.put("RAW", hasRaw)
        obj.put("TONEMAP_AVAILABLE_TONE_MAP_MODES", JSONArray(toneModes.map { toneMapModeName(it) }))
        obj.put("TONEMAP_MAX_CURVE_POINTS", maxCurvePoints)
        obj.put("JPEG_SIZE", "${jpegSize.width}x${jpegSize.height}")
        obj.put("PREVIEW_YUV_SIZE", "${yuvSize.width}x${yuvSize.height}")
        obj.put("PREVIEW_YUV_CANDIDATES", JSONArray(yuvCandidates.map { "${it.width}x${it.height}" }))
        return obj
    }

    private fun buildCapabilityText(): String {
        return buildString {
            appendLine("MANUAL_SENSOR: $hasManualSensor")
            appendLine("MANUAL_POST_PROCESSING: $hasManualPost")
            appendLine("RAW: $hasRaw")
            appendLine("Tone modes: ${toneModes.joinToString { toneMapModeName(it) }}")
            appendLine("TONEMAP_MAX_CURVE_POINTS: $maxCurvePoints")
            appendLine("JPEG ${jpegSize.width}×${jpegSize.height}")
            appendLine("Preview YUV ${yuvSize.width}×${yuvSize.height}")
            appendLine("Preview YUV candidates: ${yuvCandidates.joinToString { "${it.width}×${it.height}" }}")
            appendLine("ISO range: ${isoRange?.lower}-${isoRange?.upper}")
        }.trim()
    }

    private fun requestedToneCurveJson(setting: ScientificSetting): Any {
        val points = toneCurvePoints(setting.tone)
        val arr = JSONArray()
        points.forEach { pair -> arr.put(JSONArray().put(pair.first).put(pair.second)) }
        return JSONObject().put("point_count", points.size).put("rgb", arr)
    }

    private fun tonemapCurveJson(curve: TonemapCurve): JSONObject {
        val obj = JSONObject()
        obj.put("point_count_red", curve.getPointCount(TonemapCurve.CHANNEL_RED))
        obj.put("point_count_green", curve.getPointCount(TonemapCurve.CHANNEL_GREEN))
        obj.put("point_count_blue", curve.getPointCount(TonemapCurve.CHANNEL_BLUE))
        obj.put("red", curveChannelJson(curve, TonemapCurve.CHANNEL_RED))
        obj.put("green", curveChannelJson(curve, TonemapCurve.CHANNEL_GREEN))
        obj.put("blue", curveChannelJson(curve, TonemapCurve.CHANNEL_BLUE))
        return obj
    }

    private fun curveChannelJson(curve: TonemapCurve, channel: Int): JSONArray {
        val arr = FloatArray(curve.getPointCount(channel) * 2)
        curve.copyColorCurve(channel, arr, 0)
        val json = JSONArray()
        var i = 0
        while (i < arr.size) {
            json.put(JSONArray().put(arr[i].toDouble()).put(arr[i + 1].toDouble()))
            i += 2
        }
        return json
    }

    private fun gainsJson(r: Float, g1: Float, g2: Float, b: Float): JSONObject {
        return JSONObject()
            .put("red", r.toDouble())
            .put("green_even", g1.toDouble())
            .put("green_odd", g2.toDouble())
            .put("blue", b.toDouble())
    }

    private fun identityTransformJson(): JSONArray = transformJson(identityTransform)

    private fun transformJson(transform: ColorSpaceTransform): JSONArray {
        val rows = JSONArray()
        for (row in 0..2) {
            val r = JSONArray()
            for (col in 0..2) {
                val q = transform.getElement(col, row)
                r.put(q.numerator.toDouble() / q.denominator.toDouble())
            }
            rows.put(r)
        }
        return rows
    }

    private fun toneMapModeName(mode: Int?): String = when (mode) {
        CameraMetadata.TONEMAP_MODE_CONTRAST_CURVE -> "CONTRAST_CURVE"
        CameraMetadata.TONEMAP_MODE_FAST -> "FAST"
        CameraMetadata.TONEMAP_MODE_HIGH_QUALITY -> "HIGH_QUALITY"
        CameraMetadata.TONEMAP_MODE_GAMMA_VALUE -> "GAMMA_VALUE"
        CameraMetadata.TONEMAP_MODE_PRESET_CURVE -> "PRESET_CURVE"
        null -> "null"
        else -> "UNKNOWN($mode)"
    }

    private fun saveBytes(
        relativePath: String,
        filename: String,
        mimeType: String,
        bytes: ByteArray
    ) {
        val uri = createDocumentUri(relativePath, filename, mimeType)
        try {
            activity.contentResolver.openOutputStream(uri)?.use { it.write(bytes) }
                ?: throw IllegalStateException("Could not open output stream for $filename")
            finishPendingUri(uri)
        } catch (e: Exception) {
            activity.contentResolver.delete(uri, null, null)
            throw e
        }
    }

    private fun createDocumentUri(relativePath: String, filename: String, mimeType: String): Uri {
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, filename)
            put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
            put(MediaStore.MediaColumns.RELATIVE_PATH, relativePath)
            put(MediaStore.MediaColumns.IS_PENDING, 1)
        }

        return activity.contentResolver.insert(
            MediaStore.Files.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY),
            values
        ) ?: throw IllegalStateException("MediaStore could not create $filename")
    }

    private fun finishPendingUri(uri: Uri) {
        val values = ContentValues().apply {
            put(MediaStore.MediaColumns.IS_PENDING, 0)
        }
        activity.contentResolver.update(uri, values, null, null)
    }

    private fun planeBytes(image: MediaImage, planeIndex: Int): ByteArray {
        val duplicate = image.planes[planeIndex].buffer.duplicate()
        duplicate.rewind()
        return ByteArray(duplicate.remaining()).also { duplicate.get(it) }
    }

    private fun yuv420ToPreviewBitmap(
        image: MediaImage,
        targetWidth: Int,
        targetHeight: Int
    ): Bitmap {
        val srcWidth = image.width
        val srcHeight = image.height
        val outWidth = minOf(targetWidth, srcWidth)
        val outHeight = minOf(targetHeight, srcHeight)

        val yPlane = image.planes[0]
        val uPlane = image.planes[1]
        val vPlane = image.planes[2]

        val yBytes = planeBytes(image, 0)
        val uBytes = planeBytes(image, 1)
        val vBytes = planeBytes(image, 2)

        val pixels = IntArray(outWidth * outHeight)

        for (row in 0 until outHeight) {
            val srcRow = row * srcHeight / outHeight
            val uvRow = srcRow / 2

            for (col in 0 until outWidth) {
                val srcCol = col * srcWidth / outWidth
                val uvCol = srcCol / 2

                val yIndex = srcRow * yPlane.rowStride + srcCol * yPlane.pixelStride
                val uIndex = uvRow * uPlane.rowStride + uvCol * uPlane.pixelStride
                val vIndex = uvRow * vPlane.rowStride + uvCol * vPlane.pixelStride

                val y = yBytes[yIndex].toInt().and(0xFF)
                val u = uBytes[uIndex].toInt().and(0xFF) - 128
                val v = vBytes[vIndex].toInt().and(0xFF) - 128

                val yf = y.toFloat()
                val r = (yf + 1.402f * v).roundToInt().coerceIn(0, 255)
                val g = (yf - 0.344136f * u - 0.714136f * v).roundToInt().coerceIn(0, 255)
                val b = (yf + 1.772f * u).roundToInt().coerceIn(0, 255)

                pixels[row * outWidth + col] = Color.rgb(r, g, b)
            }
        }

        return Bitmap.createBitmap(
            pixels,
            outWidth,
            outHeight,
            Bitmap.Config.ARGB_8888
        )
    }

    private fun rotateBitmap(bitmap: Bitmap, degrees: Int): Bitmap {
        if (degrees % 360 == 0) return bitmap
        val matrix = Matrix().apply { postRotate(degrees.toFloat()) }
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
    }

    private fun jpegOrientation(): Int {
        val sensorOrientation = characteristics?.get(CameraCharacteristics.SENSOR_ORIENTATION) ?: 90
        val rotation = activity.windowManager.defaultDisplay.rotation
        val deviceDegrees = when (rotation) {
            Surface.ROTATION_0 -> 0
            Surface.ROTATION_90 -> 90
            Surface.ROTATION_180 -> 180
            Surface.ROTATION_270 -> 270
            else -> 0
        }
        return (sensorOrientation + deviceDegrees + 360) % 360
    }

    private fun exposureNsFor(denominator: Double): Long =
        kotlin.math.round(1_000_000_000.0 / denominator).toLong()

    private fun clampIso(value: Int): Int = isoRange?.let {
        value.coerceIn(it.lower, it.upper)
    } ?: value

    private fun clampExposure(value: Long): Long = exposureRange?.let {
        value.coerceIn(it.lower, it.upper)
    } ?: value

    private fun fmt(v: Float): String = String.format(Locale.US, "%.5f", v)

    fun closeCamera() {
        cameraHandler.post {
            try {
                captureGeneration++
                captureRunning = false
                pendingCapture = null
                previewRunning = false
                lockedFocusDistance = null
                torchOn = false
                mainHandler.post { AppState.capturing.value = false; AppState.ready.value = false; AppState.torch.value = false; AppState.preview.value = null; onProgress("") }

                session?.close()
                session = null

                cameraDevice?.close()
                cameraDevice = null

                yuvReader?.close()
                yuvReader = null

                jpegReader?.close()
                jpegReader = null

            } catch (_: Exception) {
            }
        }
    }
}
