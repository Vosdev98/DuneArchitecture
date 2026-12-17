import Foundation

/// The only writer of saved values. Add a named property per value instead of passing keys around.
public struct Store: Sendable {
    public init() {}

    public func string(_ key: String) -> String? {
        UserDefaults.standard.string(forKey: key)
    }

    public func set(_ value: String, for key: String) {
        UserDefaults.standard.set(value, forKey: key)
    }
}
