//Copyright (C) 2026 Raymond Ching-Min Lin
//SPDX-License-Identifier: GPL-3.0-or-later
import Foundation
import SwiftData

@Model
final class CameraPreset {
    var name: String
    var iso: Double
    var shutterDenominator: Double
    var temperature: Double
    var tint: Double
    var createdAt: Date

    init(
        name: String,
        iso: Double,
        shutterDenominator: Double,
        temperature: Double,
        tint: Double,
        createdAt: Date = .now
    ) {
        self.name = name
        self.iso = iso
        self.shutterDenominator = shutterDenominator
        self.temperature = temperature
        self.tint = tint
        self.createdAt = createdAt
    }
}
