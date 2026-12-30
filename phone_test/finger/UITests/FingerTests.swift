import XCTest

/// A finger and an eye for the Python tests: does what stands in /…/hubbridge/cmd_N.json and answers in res_N.json.
final class FingerTests: XCTestCase {
    override func setUp() { continueAfterFailure = true }

    func testFinger() throws {
        let home = ProcessInfo.processInfo.environment["SIMULATOR_HOST_HOME"] ?? "/tmp"
        let folder = home + "/hubbridge", files = FileManager.default
        let board = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        try? "ready".write(toFile: folder + "/ready", atomically: true, encoding: .utf8)
        var n = 0
        let end = Date().addingTimeInterval(3000)
        while Date() < end {
            let path = folder + "/cmd_\(n).json"
            guard files.fileExists(atPath: path), let raw = files.contents(atPath: path), let order = (try? JSONSerialization.jsonObject(with: raw)) as? [String: Any] else {
                Thread.sleep(forTimeInterval: 0.1)
                continue
            }
            var answer: [String: Any] = ["ok": true]
            let what = order["do"] as? String ?? "", app = XCUIApplication(bundleIdentifier: order["app"] as? String ?? "com.apple.mobilesafari")
            func spot(_ x: String, _ y: String) -> XCUICoordinate {
                return board.coordinate(withNormalizedOffset: CGVector(dx: 0, dy: 0)).withOffset(CGVector(dx: order[x] as? Double ?? 0, dy: order[y] as? Double ?? 0))
            }
            switch what {
            case "tree":
                do {
                    var out: [[Any]] = []
                    func walk(_ s: XCUIElementSnapshot) {
                        let value = s.value.map { "\($0)" } ?? "", f = s.frame
                        if (!s.label.isEmpty || !value.isEmpty) && f.width.isFinite && f.height.isFinite && f.minX.isFinite && f.minY.isFinite {
                            out.append([s.label, value, Double(f.midX), Double(f.midY), Double(f.width), Double(f.height), Int(s.elementType.rawValue)])
                        }
                        for c in s.children { walk(c) }
                    }
                    walk(try app.snapshot())
                    answer["nodes"] = out
                } catch {
                    answer = ["ok": false, "why": "\(error)"]
                }
            case "tap": spot("x", "y").tap()
            case "press":
                let hits = app.descendants(matching: .any).matching(NSPredicate(format: "label == %@", order["text"] as? String ?? ""))
                let one = hits.firstMatch
                if one.waitForExistence(timeout: 6) { one.tap() } else { answer = ["ok": false, "why": "not there: \(order["text"] ?? "")"] }
            case "drag": spot("x1", "y1").press(forDuration: 0.05, thenDragTo: spot("x2", "y2"))
            case "type": app.typeText(order["text"] as? String ?? "")
            case "home": XCUIDevice.shared.press(.home)
            case "open":
                if let u = URL(string: order["url"] as? String ?? "") { XCUIDevice.shared.system.open(u) }
            case "close": app.terminate()
            case "state": answer["state"] = Int(app.state.rawValue)
            case "end": return
            default: answer = ["ok": false, "why": "unknown"]
            }
            let data = (try? JSONSerialization.data(withJSONObject: answer)) ?? Data("{\"ok\":false}".utf8)
            try? data.write(to: URL(fileURLWithPath: folder + "/res_\(n).tmp"))
            try? files.moveItem(atPath: folder + "/res_\(n).tmp", toPath: folder + "/res_\(n).json")
            n += 1
        }
    }
}
