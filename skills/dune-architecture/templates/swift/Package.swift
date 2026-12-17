// swift-tools-version: 6.0
import PackageDescription

let featureNames: [String] = []

let features: [Target] = featureNames.flatMap { name in
    [
        .target(name: name, dependencies: ["Core"], path: "Sources/Features/\(name)"),
        .testTarget(name: "\(name)Tests", dependencies: [.byName(name: name), "Core"]),
    ]
}

let package = Package(
    name: "{{PROJECT}}",
    platforms: [.macOS(.v14), .iOS(.v17)],
    targets: [
        .target(name: "Core"),
        .executableTarget(name: "App", dependencies: ["Core"] + featureNames.map { .byName(name: $0) }),
        .testTarget(name: "AppTests", dependencies: ["App"]),
    ] + features
)
