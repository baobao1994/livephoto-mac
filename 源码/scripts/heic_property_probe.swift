import Foundation
import ImageIO
import CoreGraphics

let path = CommandLine.arguments[1]
guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil) else {
    print("打不开 \(path)")
    exit(1)
}
let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any] ?? [:]
let exif = props[kCGImagePropertyExifDictionary] as? [CFString: Any] ?? [:]
let tiff = props[kCGImagePropertyTIFFDictionary] as? [CFString: Any] ?? [:]
print("文件: \(path)")
print("  文件格式    : \(CGImageSourceGetType(src) as String?)")
print("  像素尺寸    : \(props[kCGImagePropertyPixelWidth] ?? 0) x \(props[kCGImagePropertyPixelHeight] ?? 0)")
print("  EXIF 键数   : \(exif.count)")
let maker = exif[kCGImagePropertyExifMakerNote] as? Data
print("  MakerNote   : \(maker.map { "\($0.count) 字节" } ?? "【无】")")
print("  DateTime    : \(exif[kCGImagePropertyExifDateTimeOriginal] as? String ?? "【无】")")
print("  GPS 存在    : \(props[kCGImagePropertyGPSDictionary] != nil)")
print("  TIFF Make   : \(tiff[kCGImagePropertyTIFFMake] as? String ?? "【无】")")
print("  TIFF Model  : \(tiff[kCGImagePropertyTIFFModel] as? String ?? "【无】")")
if let maker {
    let text = String(decoding: maker, as: UTF8.self)
    if let r = text.range(of: "[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}", options: .regularExpression) {
        print("  ✅ ContentIdentifier: \(text[r])")
    } else {
        print("  ❌ MakerNote 里没有 ContentIdentifier")
    }
}
