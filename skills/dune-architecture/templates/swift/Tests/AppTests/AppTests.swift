import Testing
@testable import App

@Test func featureNamesAreUnique() {
    let names = allFeatures.map(\.name)
    #expect(Set(names).count == names.count)
}
