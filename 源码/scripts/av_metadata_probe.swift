import Foundation
import AVFoundation

let path = CommandLine.arguments[1]
let asset = AVURLAsset(url: URL(fileURLWithPath: path))
let sem = DispatchSemaphore(value: 0)
var lines: [String] = []
Task {
    if let items = try? await asset.load(.metadata) {
        for item in items {
            let key = item.commonKey?.rawValue ?? item.key as? String ?? "?"
            var value = ""
            if let s = item.stringValue { value = s }
            else if let n = item.dataValue { value = "\(n.count) 字节: \(n.prefix(48).map { String(format: "%02x", $0) }.joined())" }
            else {
                let raw = item.value as? AnyObject
                if let n = raw as? NSNumber { value = "\(n)" }
                else { value = "(\(type(of: raw)))" }
            }
            lines.append(String(format: "  %-58s = %@", (key as NSString).utf8String!, value))
        }
    }
    sem.signal()
}
_ = sem.wait(timeout: .now() + 20)
print("文件: \(path)")
if lines.isEmpty { print("  【没有可读元数据】") }
for l in lines.sorted() { print(l) }
