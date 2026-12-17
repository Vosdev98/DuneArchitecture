# Swift

Needs Swift 6 and Python 3.9 or newer, because the checker is a Python script.

1. Run the installer. Each feature is its own Swift module. `check` blocks one feature importing another. The compiler
   does not reliably: SwiftPM builds every module into one folder, so an undeclared import compiles once the other
   module has been built.
2. `sh scripts/dune.sh sync` rewrites the feature list in `Package.swift` and the generated registry. `new` runs it for
   you. Run it after deleting or renaming a feature.

For an iOS or Mac app, keep this package for `Core` and the features, and have the Xcode app target depend on it. Change
`Feature` so it carries a SwiftUI view instead of `run`.

`Tests/AppTests/` checks that no two features share a name, so `swift test` also has a test to run before the first
feature exists.

SwiftLint is optional. If it is installed, `.swiftlint.yml` adds its own force-unwrap rules.

Never give a type the same name as its module. `Billing.entrypoint` then looks inside the type and does not compile.
