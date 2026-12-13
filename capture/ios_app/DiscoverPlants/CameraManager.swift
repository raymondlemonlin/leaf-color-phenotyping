//Copyright (C) 2026 Raymond Ching-Min Lin
//SPDX-License-Identifier: GPL-3.0-or-later

import SwiftUI
import AVFoundation
import UIKit
import CoreImage

struct CameraValues: Codable {
    var iso: Double
    var shutterDenominator: Double
    var temperature: Double
    var tint: Double

    var shutterSeconds: Double {
        1.0 / max(shutterDenominator, 1.0)
    }
}

struct CaptureSidecarMetadata: Codable {
    var presetName: String?
    var previewFilename: String
    var capturedAt: Date
    var iso: Double
    var shutterDenominator: Double
    var shutterSeconds: Double
    var temperature: Double
    var tint: Double
    var torchOn: Bool
    var width: Int
    var height: Int
    var observedISO: Float?
    var observedExposureSeconds: Double?
    var observedWBGains: [Float]?
    var note: String
}

final class CameraManager: NSObject, ObservableObject {
    let session = AVCaptureSession()

    @Published var statusText = "Preparing camera..."
    @Published var cameraReady = false
    @Published var isCapturing = false

    @Published var lastSavedPreviewURL: URL?

    @Published var iso: Double = 90
    @Published var shutterDenominator: Double = 117
    @Published var temperature: Double = 6500
    @Published var tint: Double = 24

    @Published var isoText = "90"
    @Published var shutterText = "117"
    @Published var temperatureText = "6500"
    @Published var tintText = "24"

    @Published var isoMin: Double = 32
    @Published var isoMax: Double = 1600
    @Published var shutterDenominatorMin: Double = 1
    @Published var shutterDenominatorMax: Double = 10000
    @Published var temperatureMin: Double = 2500
    @Published var temperatureMax: Double = 10000
    @Published var tintMin: Double = -150
    @Published var tintMax: Double = 150
    @Published var isSyncingFromCamera = false
    @Published var torchOn = false

    // Built-in preset; available immediately, without saving a user preset.
    static let wb65 = CameraValues(iso: 90, shutterDenominator: 117, temperature: 6500, tint: 24)

    private let sessionQueue = DispatchQueue(label: "DiscoverPlants.Session")
    private let videoQueue = DispatchQueue(label: "DiscoverPlants.Video")
    private let photoOutput = AVCapturePhotoOutput()
    private let videoOutput = AVCaptureVideoDataOutput()

    private var cameraDevice: AVCaptureDevice?
    private let ciContext = CIContext()
    private let frameLock = NSLock()
    private var latestPreviewCGImage: CGImage?
    private var latestFrameTime: TimeInterval = 0
    private var isConfigured = false
    private var wantsSessionRunning = true


    private let settingSettlingDelay: TimeInterval = 0.5

    override init() {
        super.init()
        // Start in WB65 on every launch.
        syncTextFieldsFromValues()
        requestPermissionAndConfigure()
    }

    func startSession() {
        sessionQueue.async {
            self.wantsSessionRunning = true
            if self.isConfigured && !self.session.isRunning { self.session.startRunning() }
            DispatchQueue.main.async { self.cameraReady = self.isConfigured && self.session.isRunning }
        }
    }

    func stopSession() {
        sessionQueue.async {
            self.wantsSessionRunning = false
            if self.session.isRunning { self.session.stopRunning() }
            self.frameLock.lock()
            self.latestPreviewCGImage = nil
            self.latestFrameTime = 0
            self.frameLock.unlock()
            DispatchQueue.main.async { self.cameraReady = false }
        }
    }

    private func requestPermissionAndConfigure() {
        switch AVCaptureDevice.authorizationStatus(for: .video) {
        case .authorized:
            configureSession()
        case .notDetermined:
            AVCaptureDevice.requestAccess(for: .video) { granted in
                granted ? self.configureSession() : self.setStatus("Camera permission denied.")
            }
        default:
            setStatus("Camera permission is not available.")
        }
    }

    private func configureSession() {
        sessionQueue.async {
            guard !self.isConfigured else { return }
            self.session.beginConfiguration()
            self.session.sessionPreset = .photo

            guard let device = AVCaptureDevice.default(
                .builtInWideAngleCamera,
                for: .video,
                position: .back
            ) else {
                self.session.commitConfiguration()
                self.setStatus("Rear wide camera not found.")
                return
            }

            self.cameraDevice = device

            do {
                let input = try AVCaptureDeviceInput(device: device)

                guard self.session.canAddInput(input) else {
                    self.session.commitConfiguration()
                    self.setStatus("Could not add camera input.")
                    return
                }
                self.session.addInput(input)

                guard self.session.canAddOutput(self.photoOutput) else {
                    self.session.commitConfiguration()
                    self.setStatus("Could not add photo output.")
                    return
                }
                self.session.addOutput(self.photoOutput)

                // Keep the established .photo session/output topology for live-frame consistency.
                // No still-photo capture is requested; only video frames are saved.
                self.photoOutput.maxPhotoQualityPrioritization = .quality

                self.videoOutput.videoSettings = [
                    kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA
                ]
                self.videoOutput.alwaysDiscardsLateVideoFrames = true
                self.videoOutput.setSampleBufferDelegate(self, queue: self.videoQueue)

                guard self.session.canAddOutput(self.videoOutput) else {
                    self.session.commitConfiguration()
                    self.setStatus("Could not add live video output.")
                    return
                }
                self.session.addOutput(self.videoOutput)

                self.session.commitConfiguration()

                self.updateRanges(device)
                self.configureInitialState(device)
                self.isConfigured = true

                if self.wantsSessionRunning && !self.session.isRunning {
                    self.session.startRunning()
                }

                DispatchQueue.main.async { self.cameraReady = self.session.isRunning }
                self.setStatus("Camera ready — WB65.")

            } catch {
                self.session.commitConfiguration()
                self.setStatus("Camera setup error: \(error.localizedDescription)")
            }
        }
    }

    private func configureInitialState(_ device: AVCaptureDevice) {
        do {
            try device.lockForConfiguration()
            if device.isFocusModeSupported(.continuousAutoFocus) {
                device.focusMode = .continuousAutoFocus
            }
            if device.hasTorch { device.torchMode = .off }
            device.unlockForConfiguration()
            applyManualSettingsOnQueue(currentValues())
        } catch {
            setStatus("Initial camera state error: \(error.localizedDescription)")
        }
    }

    private func updateRanges(_ device: AVCaptureDevice) {
        let minISO = Double(device.activeFormat.minISO)
        let maxISO = Double(device.activeFormat.maxISO)
        let minSec = CMTimeGetSeconds(device.activeFormat.minExposureDuration)
        let maxSec = CMTimeGetSeconds(device.activeFormat.maxExposureDuration)

        DispatchQueue.main.async {
            self.isoMin = minISO
            self.isoMax = maxISO
            self.shutterDenominatorMin = maxSec > 0 ? max(1, 1.0 / maxSec) : 1
            self.shutterDenominatorMax = minSec > 0 ? min(10000, max(1000, 1.0 / minSec)) : 10000

            self.iso = self.clamp(self.iso, self.isoMin, self.isoMax)
            self.shutterDenominator = self.clamp(
                self.shutterDenominator,
                self.shutterDenominatorMin,
                self.shutterDenominatorMax
            )
            self.syncTextFieldsFromValues()
        }
    }

    func userChangedSlider() {
        guard !isSyncingFromCamera else { return }
        syncTextFieldsFromValues()
        applyManualSettingsFromUI()
    }

    func applyTypedValues() {
        if let v = Double(isoText.trimmingCharacters(in: .whitespacesAndNewlines)) {
            iso = clamp(v, isoMin, isoMax)
        }
        if let v = parseShutter(shutterText) {
            shutterDenominator = clamp(v, shutterDenominatorMin, shutterDenominatorMax)
        }
        if let v = Double(temperatureText.trimmingCharacters(in: .whitespacesAndNewlines)) {
            temperature = clamp(v, temperatureMin, temperatureMax)
        }
        if let v = Double(tintText.trimmingCharacters(in: .whitespacesAndNewlines)) {
            tint = clamp(v, tintMin, tintMax)
        }

        syncTextFieldsFromValues()
        applyManualSettingsFromUI()
    }

    func applyWB65() {
        guard !isCapturing else { return }
        let p = Self.wb65
        isSyncingFromCamera = true
        iso = clamp(p.iso, isoMin, isoMax)
        shutterDenominator = clamp(p.shutterDenominator, shutterDenominatorMin, shutterDenominatorMax)
        temperature = clamp(p.temperature, temperatureMin, temperatureMax)
        tint = clamp(p.tint, tintMin, tintMax)
        syncTextFieldsFromValues()
        applyManualSettingsFromUI()
        setTorch(false)
        DispatchQueue.main.async { self.isSyncingFromCamera = false }
        statusText = "WB65 applied."
    }

    func applyManualSettingsFromUI() {
        let values = currentValues()
        sessionQueue.async {
            self.applyManualSettingsOnQueue(values)
        }
    }

    @discardableResult
    private func applyManualSettingsOnQueue(_ values: CameraValues) -> Bool {
        guard let device = cameraDevice else { return false }

        do {
            try device.lockForConfiguration()
            guard device.isExposureModeSupported(.custom) && device.isWhiteBalanceModeSupported(.locked) else {
                device.unlockForConfiguration()
                setStatus("Manual exposure or locked white balance unavailable.")
                return false
            }

            if device.isExposureModeSupported(.custom) {
                let isoValue = Float(clamp(
                    values.iso,
                    Double(device.activeFormat.minISO),
                    Double(device.activeFormat.maxISO)
                ))

                let minSec = CMTimeGetSeconds(device.activeFormat.minExposureDuration)
                let maxSec = CMTimeGetSeconds(device.activeFormat.maxExposureDuration)
                let seconds = clamp(values.shutterSeconds, minSec, maxSec)
                let duration = CMTime(seconds: seconds, preferredTimescale: 1_000_000_000)

                device.setExposureModeCustom(
                    duration: duration,
                    iso: isoValue,
                    completionHandler: nil
                )
            }

            if device.isWhiteBalanceModeSupported(.locked) {
                let tempTint = AVCaptureDevice.WhiteBalanceTemperatureAndTintValues(
                    temperature: Float(values.temperature),
                    tint: Float(values.tint)
                )

                var gains = device.deviceWhiteBalanceGains(for: tempTint)
                gains = clampWBGains(gains, device: device)

                device.setWhiteBalanceModeLocked(with: gains, completionHandler: nil)
            }

            device.unlockForConfiguration()
            return true

        } catch {
            setStatus("Manual setting error: \(error.localizedDescription)")
            return false
        }
    }

    func forceAutoFocus() {
        sessionQueue.async {
            guard let device = self.cameraDevice else { return }

            do {
                try device.lockForConfiguration()

                if device.isFocusPointOfInterestSupported {
                    device.focusPointOfInterest = CGPoint(x: 0.5, y: 0.5)
                }
                if device.isFocusModeSupported(.autoFocus) {
                    device.focusMode = .autoFocus
                }

                device.unlockForConfiguration()
                self.setStatus("Auto Focus triggered.")

                self.sessionQueue.asyncAfter(deadline: .now() + 0.8) {
                    do {
                        try device.lockForConfiguration()
                        if device.isFocusModeSupported(.continuousAutoFocus) {
                            device.focusMode = .continuousAutoFocus
                        }
                        device.unlockForConfiguration()
                    } catch { }
                }
            } catch {
                self.setStatus("Auto Focus error: \(error.localizedDescription)")
            }
        }
    }

    func resetCameraToAuto() {
        sessionQueue.async {
            guard let device = self.cameraDevice else { return }

            do {
                try device.lockForConfiguration()
                if device.isExposureModeSupported(.continuousAutoExposure) {
                    device.exposureMode = .continuousAutoExposure
                }
                if device.isWhiteBalanceModeSupported(.continuousAutoWhiteBalance) {
                    device.whiteBalanceMode = .continuousAutoWhiteBalance
                }
                if device.isFocusModeSupported(.continuousAutoFocus) {
                    device.focusMode = .continuousAutoFocus
                }
                device.unlockForConfiguration()

                self.sessionQueue.asyncAfter(deadline: .now() + 1.0) {
                    self.readAutoValues()
                }
            } catch {
                self.setStatus("Reset error: \(error.localizedDescription)")
            }
        }
    }

    private func readAutoValues() {
        guard let device = cameraDevice else { return }

        let seconds = CMTimeGetSeconds(device.exposureDuration)
        let wb = device.temperatureAndTintValues(for: device.deviceWhiteBalanceGains)

        let values = CameraValues(
            iso: Double(device.iso),
            shutterDenominator: seconds > 0 ? 1.0 / seconds : shutterDenominator,
            temperature: Double(wb.temperature),
            tint: Double(wb.tint)
        )

        DispatchQueue.main.async {
            self.isSyncingFromCamera = true
            self.iso = self.clamp(values.iso, self.isoMin, self.isoMax)
            self.shutterDenominator = self.clamp(
                values.shutterDenominator,
                self.shutterDenominatorMin,
                self.shutterDenominatorMax
            )
            self.temperature = self.clamp(values.temperature, self.temperatureMin, self.temperatureMax)
            self.tint = self.clamp(values.tint, self.tintMin, self.tintMax)
            self.syncTextFieldsFromValues()
            self.isSyncingFromCamera = false
            self.statusText = "Auto values read into UI."
        }
    }

    func toggleTorch() {
        setTorch(!torchOn)
    }

    func setTorch(_ enabled: Bool) {
        sessionQueue.async {
            guard let device = self.cameraDevice, device.hasTorch else {
                self.setStatus("Torch not available.")
                return
            }

            do {
                try device.lockForConfiguration()
                if enabled {
                    try device.setTorchModeOn(level: 1.0)
                } else {
                    device.torchMode = .off
                }
                device.unlockForConfiguration()

                DispatchQueue.main.async {
                    self.torchOn = enabled
                }
            } catch {
                self.setStatus("Torch error: \(error.localizedDescription)")
            }
        }
    }

    func captureCurrentSettings() {
        // Called on the UI thread. Apply typed values before taking the frame.
        guard cameraReady && !isCapturing else { return }
        applyTypedValues()
        let values = currentValues()
        isCapturing = true
        statusText = "Preparing PNG capture…"
        sessionQueue.async {
            guard self.applyManualSettingsOnQueue(values) else {
                self.finishCapture("Capture failed: manual settings could not be applied.")
                return
            }
            self.sessionQueue.asyncAfter(deadline: .now() + self.settingSettlingDelay) {
                // Require a frame received after the settling delay, not a cached old frame.
                let after = ProcessInfo.processInfo.systemUptime
                self.saveFreshFrame(values: values, after: after, deadline: after + 2.0)
            }
        }
    }

    private func saveFreshFrame(values: CameraValues, after: TimeInterval, deadline: TimeInterval) {
        frameLock.lock()
        let cg = latestFrameTime >= after ? latestPreviewCGImage : nil
        frameLock.unlock()
        guard let cg, session.isRunning else {
            if session.isRunning && ProcessInfo.processInfo.systemUptime < deadline {
                sessionQueue.asyncAfter(deadline: .now() + 0.05) {
                    self.saveFreshFrame(values: values, after: after, deadline: deadline)
                }
            } else {
                finishCapture("Capture failed: no fresh live frame.")
            }
            return
        }
        let cropped = centerCrop3x4(cg)
        guard let data = UIImage(cgImage: cropped).pngData() else {
            finishCapture("Capture failed: could not encode PNG.")
            return
        }
        let p = Self.wb65
        let isWB65 = abs(values.iso - p.iso) < 0.001 &&
            abs(values.shutterDenominator - p.shutterDenominator) < 0.001 &&
            abs(values.temperature - p.temperature) < 0.001 && abs(values.tint - p.tint) < 0.001 &&
            cameraDevice?.torchMode != .on
        let now = Date()
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyyMMdd_HHmmss_SSS"
        let base = "DiscoverPlant_\(isWB65 ? "WB65" : "Current")_\(f.string(from: now))"
        let folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let png = folder.appendingPathComponent(base + ".png")
        let json = folder.appendingPathComponent(base + "_settings.json")
        let gains = cameraDevice?.deviceWhiteBalanceGains
        let observedExposure = cameraDevice.map { CMTimeGetSeconds($0.exposureDuration) }
        let metadata = CaptureSidecarMetadata(
            presetName: isWB65 ? "WB65" : nil, previewFilename: png.lastPathComponent,
            capturedAt: now, iso: values.iso, shutterDenominator: values.shutterDenominator,
            shutterSeconds: values.shutterSeconds, temperature: values.temperature, tint: values.tint,
            torchOn: cameraDevice?.torchMode == .on, width: cropped.width, height: cropped.height,
            observedISO: cameraDevice?.iso,
            observedExposureSeconds: observedExposure.flatMap { $0.isFinite ? $0 : nil },
            observedWBGains: gains.map { [$0.redGain, $0.greenGain, $0.blueGain] },
            note: "Requested settings plus device readback at save time (not frame-specific metadata). Apple-processed live BGRA frame, oriented right and center-cropped to 3:4. Frame rate not explicitly controlled.")
        do {
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
            encoder.dateEncodingStrategy = .iso8601
            let metadataData = try encoder.encode(metadata)
            try data.write(to: png, options: .atomic)
            do { try metadataData.write(to: json, options: .atomic) }
            catch { try? FileManager.default.removeItem(at: png); throw error }
            DispatchQueue.main.async { self.lastSavedPreviewURL = png }
            finishCapture("Saved PNG + JSON (\(cropped.width) × \(cropped.height)).")
        } catch {
            finishCapture("Capture failed: \(error.localizedDescription)")
        }
    }

    private func finishCapture(_ message: String) {
        DispatchQueue.main.async {
            self.statusText = message
            self.isCapturing = false
        }
    }

    private func centerCrop3x4(_ cg: CGImage) -> CGImage {
        let w = CGFloat(cg.width)
        let h = CGFloat(cg.height)
        let target: CGFloat = 3.0 / 4.0
        let aspect = w / h
        let rect: CGRect

        if aspect > target {
            let newW = h * target
            rect = CGRect(x: (w - newW) / 2, y: 0, width: newW, height: h)
        } else {
            let newH = w / target
            rect = CGRect(x: 0, y: (h - newH) / 2, width: w, height: newH)
        }

        return cg.cropping(to: rect) ?? cg
    }

    func currentValues() -> CameraValues {
        CameraValues(
            iso: iso,
            shutterDenominator: shutterDenominator,
            temperature: temperature,
            tint: tint
        )
    }

    func syncTextFieldsFromValues() {
        isoText = String(format: "%.0f", iso)
        shutterText = String(format: "%.0f", shutterDenominator)
        temperatureText = String(format: "%.0f", temperature)
        tintText = String(format: "%.0f", tint)
    }

    private func parseShutter(_ input: String) -> Double? {
        let s = input
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .replacingOccurrences(of: " ", with: "")

        if s.contains("/") {
            let p = s.split(separator: "/")
            if p.count == 2,
               let n = Double(p[0]),
               let d = Double(p[1]),
               n > 0, d > 0 {
                return 1.0 / (n / d)
            }
        }

        if let d = Double(s), d > 0 {
            return d
        }

        let cleaned = s
            .replacingOccurrences(of: "sec", with: "")
            .replacingOccurrences(of: "s", with: "")

        if let seconds = Double(cleaned), seconds > 0 {
            return 1.0 / seconds
        }

        return nil
    }

    private func clampWBGains(
        _ gains: AVCaptureDevice.WhiteBalanceGains,
        device: AVCaptureDevice
    ) -> AVCaptureDevice.WhiteBalanceGains {
        let maxGain = device.maxWhiteBalanceGain

        return AVCaptureDevice.WhiteBalanceGains(
            redGain: min(max(gains.redGain, 1.0), maxGain),
            greenGain: min(max(gains.greenGain, 1.0), maxGain),
            blueGain: min(max(gains.blueGain, 1.0), maxGain)
        )
    }

    private func clamp(_ value: Double, _ low: Double, _ high: Double) -> Double {
        min(max(value, low), high)
    }

    private func setStatus(_ text: String) {
        DispatchQueue.main.async {
            self.statusText = text
        }
    }


}

extension CameraManager: AVCaptureVideoDataOutputSampleBufferDelegate {
    func captureOutput(
        _ output: AVCaptureOutput,
        didOutput sampleBuffer: CMSampleBuffer,
        from connection: AVCaptureConnection
    ) {
        guard let pixelBuffer = CMSampleBufferGetImageBuffer(sampleBuffer) else {
            return
        }

        var image = CIImage(cvPixelBuffer: pixelBuffer)
        image = image.oriented(.right)

        guard let cg = ciContext.createCGImage(image, from: image.extent) else {
            return
        }

        frameLock.lock()
        latestPreviewCGImage = cg
        latestFrameTime = ProcessInfo.processInfo.systemUptime
        frameLock.unlock()
    }
}
