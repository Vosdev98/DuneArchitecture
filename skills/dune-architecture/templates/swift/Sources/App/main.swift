import Core
import Foundation

let arguments = Array(CommandLine.arguments.dropFirst())

if let feature = allFeatures.first(where: { $0.name == arguments.first }) {
    try await feature.run(Array(arguments.dropFirst()))
} else {
    for feature in allFeatures { print("\(feature.name): \(feature.summary)") }
    exit(arguments.isEmpty ? 0 : 1)
}
