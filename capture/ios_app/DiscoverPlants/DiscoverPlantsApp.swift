//Copyright (C) 2026 Raymond Ching-Min Lin
//SPDX-License-Identifier: GPL-3.0-or-later
import SwiftUI
import SwiftData

@main
struct DiscoverPlantsApp: App {
    var sharedModelContainer: ModelContainer = {
        let schema = Schema([
            CameraPreset.self
        ])

        let configuration = ModelConfiguration(
            schema: schema,
            isStoredInMemoryOnly: false
        )

        do {
            return try ModelContainer(
                for: schema,
                configurations: [configuration]
            )
        } catch {
            fatalError("Could not create ModelContainer: \(error)")
        }
    }()

    var body: some Scene {
        WindowGroup {
            ContentView()
        }
        .modelContainer(sharedModelContainer)
    }
}
