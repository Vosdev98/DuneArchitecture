/// Each Sources/Features/<Name>/Entrypoint.swift exposes one of these as `entrypoint`.
public protocol Feature: Sendable {
    var name: String { get }
    var summary: String { get }
    func run(_ arguments: [String]) async throws
}
