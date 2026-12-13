//Copyright (C) 2026 Raymond Ching-Min Lin
//SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI

struct ContentView: View {
    @StateObject private var camera = CameraManager()

    @State private var guidePoint = CGPoint(x: 0.5, y: 0.5) // normalized
    @State private var guideLocked = true
    @State private var showPositionControls = false
    @AppStorage("DiscoverPlants.GuideP1X") private var p1x = 0.5
    @AppStorage("DiscoverPlants.GuideP1Y") private var p1y = 0.5
    @AppStorage("DiscoverPlants.GuideP2X") private var p2x = 0.5
    @AppStorage("DiscoverPlants.GuideP2Y") private var p2y = 0.5
    @AppStorage("DiscoverPlants.GuideP3X") private var p3x = 0.5
    @AppStorage("DiscoverPlants.GuideP3Y") private var p3y = 0.5
    @AppStorage("DiscoverPlants.GuideLastPreset") private var lastPosition = 1

    private let guideSize: CGFloat = 45

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            VStack(spacing: 0) {
                previewArea
                controlPanel
            }
        }
        .onAppear { recallPosition(lastPosition); camera.startSession() }
        .onChange(of: camera.isCapturing) { _, capturing in
            if capturing { showPositionControls = false; guideLocked = true }
        }
        .onDisappear { camera.stopSession() }
    }

    private var previewArea: some View {
        GeometryReader { geo in
            let width = geo.size.width
            let height = width * 4.0 / 3.0

            ZStack {
                CameraPreview(session: camera.session)
                    .frame(width: width, height: height)
                    .clipped()
                    .contentShape(Rectangle())
                    .gesture(DragGesture(minimumDistance: 0).onChanged { value in
                        guard !guideLocked && !camera.isCapturing else { return }
                        guidePoint = CGPoint(x: min(max(value.location.x / width, 0), 1),
                                             y: min(max(value.location.y / height, 0), 1))
                    })

                Rectangle()
                    .stroke(guideLocked ? Color.red : Color.yellow, lineWidth: 2)
                    .frame(width: guideSize, height: guideSize)
                    .position(x: min(max(guidePoint.x * width, guideSize / 2), width - guideSize / 2),
                              y: min(max(guidePoint.y * height, guideSize / 2), height - guideSize / 2))
                    .allowsHitTesting(false)

                VStack(alignment: .trailing) {
                    HStack {
                        Spacer()
                        Button("POS") { showPositionControls.toggle() }
                            .font(.caption).padding(8)
                            .background(Color.black.opacity(0.6)).cornerRadius(8)
                    }
                    if showPositionControls {
                        VStack(alignment: .trailing, spacing: 6) {
                            Button(guideLocked ? "Unlock guide" : "Lock guide") { guideLocked.toggle() }
                            HStack {
                                ForEach(1...3, id: \.self) { i in
                                    Button("P\(i)") { recallPosition(i) }
                                }
                            }
                            HStack {
                                ForEach(1...3, id: \.self) { i in
                                    Button("Save P\(i)") { savePosition(i) }.disabled(guideLocked)
                                }
                            }
                        }
                        .font(.caption).padding(8).background(Color.black.opacity(0.75)).cornerRadius(8)
                    }
                    Spacer()
                }
                .foregroundColor(.white).padding(10)
            }
            .frame(width: width, height: height)
            .position(x: geo.size.width / 2, y: height / 2)
        }
        .frame(height: UIScreen.main.bounds.width * 4.0 / 3.0)
    }

    private func recallPosition(_ i: Int) {
        switch i {
        case 2: guidePoint = CGPoint(x: p2x, y: p2y)
        case 3: guidePoint = CGPoint(x: p3x, y: p3y)
        default: guidePoint = CGPoint(x: p1x, y: p1y)
        }
        lastPosition = i
        guideLocked = true
    }

    private func savePosition(_ i: Int) {
        switch i {
        case 2: p2x = Double(guidePoint.x); p2y = Double(guidePoint.y)
        case 3: p3x = Double(guidePoint.x); p3y = Double(guidePoint.y)
        default: p1x = Double(guidePoint.x); p1y = Double(guidePoint.y)
        }
        lastPosition = i
        guideLocked = true
    }

    private var controlPanel: some View {
        ScrollView {
            VStack(spacing: 14) {
                statusBlock

                Button {
                    camera.applyWB65()
                } label: {
                    VStack(spacing: 3) {
                        Text("WB65").font(.headline)
                        Text("ISO 90 · 1/117 s · 6500 K · Tint 24").font(.caption)
                    }
                    .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .disabled(!camera.cameraReady || camera.isCapturing)

                Button {
                    camera.captureCurrentSettings()
                } label: {
                    Text("Capture Current Settings")
                        .font(.subheadline)
                        .foregroundColor(.white)
                        .frame(maxWidth: .infinity)
                        .padding()
                        .background(
                            camera.cameraReady && !camera.isCapturing
                            ? Color.teal
                            : Color.gray
                        )
                        .cornerRadius(10)
                }
                .disabled(!camera.cameraReady || camera.isCapturing)

                Text("Saves one processed PNG + settings JSON.")
                    .font(.caption)
                    .foregroundColor(.white.opacity(0.75))
                    .frame(maxWidth: .infinity, alignment: .leading)

                Divider().background(Color.white.opacity(0.3))

                manualControls
                    .disabled(camera.isCapturing || !camera.cameraReady)

                Divider().background(Color.white.opacity(0.3))

                HStack {
                    Button("Auto Focus") {
                        camera.forceAutoFocus()
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(.purple)
                    .disabled(camera.isCapturing)

                    Button(camera.torchOn ? "Torch ON" : "Torch OFF") {
                        camera.toggleTorch()
                    }
                    .buttonStyle(.borderedProminent)
                    .tint(camera.torchOn ? .orange : .gray)
                    .disabled(camera.isCapturing)
                }

                Button("Reset Camera to Auto") {
                    camera.resetCameraToAuto()
                }
                .buttonStyle(.borderedProminent)
                .tint(.red)
                .disabled(camera.isCapturing)

            }
            .padding()
        }
        .background(Color.black)
    }

    private var statusBlock: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(camera.statusText)
                .font(.footnote)
                .foregroundColor(.white)

        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
        .background(Color.white.opacity(0.12))
        .cornerRadius(10)
    }

    private var manualControls: some View {
        VStack(spacing: 14) {
            Text("Manual Camera Settings")
                .font(.headline)
                .foregroundColor(.white)
                .frame(maxWidth: .infinity, alignment: .leading)

            controlRow(
                title: "ISO",
                valueText: String(format: "%.0f", camera.iso),
                sliderValue: $camera.iso,
                range: camera.isoMin...camera.isoMax,
                text: $camera.isoText
            )

            controlRow(
                title: "Shutter",
                valueText: "1/\(String(format: "%.0f", camera.shutterDenominator)) s",
                sliderValue: $camera.shutterDenominator,
                range: camera.shutterDenominatorMin...camera.shutterDenominatorMax,
                text: $camera.shutterText
            )

            controlRow(
                title: "WB Temp",
                valueText: "\(String(format: "%.0f", camera.temperature)) K",
                sliderValue: $camera.temperature,
                range: camera.temperatureMin...camera.temperatureMax,
                text: $camera.temperatureText
            )

            controlRow(
                title: "Tint",
                valueText: String(format: "%.0f", camera.tint),
                sliderValue: $camera.tint,
                range: camera.tintMin...camera.tintMax,
                text: $camera.tintText
            )

            Button("Apply Typed Values") {
                camera.applyTypedValues()
            }
            .buttonStyle(.borderedProminent)
            .tint(.orange)
            .disabled(camera.isCapturing)
        }
    }

    private func controlRow(
        title: String,
        valueText: String,
        sliderValue: Binding<Double>,
        range: ClosedRange<Double>,
        text: Binding<String>
    ) -> some View {
        VStack(spacing: 6) {
            HStack {
                Text(title)
                    .foregroundColor(.white)
                    .frame(width: 90, alignment: .leading)

                Text(valueText)
                    .foregroundColor(.white.opacity(0.85))

                Spacer()

                TextField("", text: text)
                    .keyboardType(.default)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled(true)
                    .submitLabel(.done)
                    .onSubmit { camera.applyTypedValues() }
                    .multilineTextAlignment(.center)
                    .foregroundColor(.white)
                    .frame(width: 90)
                    .padding(6)
                    .background(Color.white.opacity(0.15))
                    .cornerRadius(8)
            }

            Slider(
                value: sliderValue,
                in: range,
                onEditingChanged: { editing in
                    if !editing {
                        camera.userChangedSlider()
                    }
                }
            )
            .disabled(camera.isCapturing)
            .onChange(of: sliderValue.wrappedValue) {
                if !camera.isSyncingFromCamera && !camera.isCapturing {
                    camera.syncTextFieldsFromValues()
                    camera.applyManualSettingsFromUI()
                }
            }
        }
    }

}
