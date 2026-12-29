// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 cavan
//
// 把成对的 JPG + MOV 直接写入 macOS“照片”资料库，成为一张 Live Photo。
// 使用 PhotoKit 的 add-only 权限，不启动 Photos.app，也不需要 AppleScript。

import Foundation
import Photos
import AppKit

final class ResultBox: @unchecked Sendable {
    private let lock = NSLock()
    private var done = false
    private var status: PHAuthorizationStatus = .notDetermined
    private var identifier: String?
    private var error: String?

    func finish(status: PHAuthorizationStatus) {
        lock.lock()
        defer { lock.unlock() }
        self.status = status
        self.done = true
    }

    func finish(identifier: String?, error: String?) {
        lock.lock()
        defer { lock.unlock() }
        self.identifier = identifier
        self.error = error
        self.done = true
    }

    var isDone: Bool {
        lock.lock()
        defer { lock.unlock() }
        return done
    }

    var snapshot: (PHAuthorizationStatus, String?, String?) {
        lock.lock()
        defer { lock.unlock() }
        return (status, identifier, error)
    }
}

func emit(_ object: [String: Any]) {
    if let data = try? JSONSerialization.data(withJSONObject: object, options: []),
       let text = String(data: data, encoding: .utf8) {
        print(text)
    }
}

func statusName(_ status: PHAuthorizationStatus) -> String {
    switch status {
    case .notDetermined: return "notDetermined"
    case .restricted: return "restricted"
    case .denied: return "denied"
    case .authorized: return "authorized"
    case .limited: return "limited"
    @unknown default: return "unknown"
    }
}

func waitForCompletion(_ box: ResultBox, timeout: TimeInterval = 300) -> Bool {
    let deadline = Date().addingTimeInterval(timeout)
    while !box.isDone && Date() < deadline {
        RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.05))
    }
    return box.isDone
}

func requestAddAuthorization() -> PHAuthorizationStatus {
    let box = ResultBox()
    PHPhotoLibrary.requestAuthorization(for: .addOnly) { status in
        box.finish(status: status)
    }
    guard waitForCompletion(box) else {
        return .notDetermined
    }
    return box.snapshot.0
}

func importPair(photo: URL, video: URL) -> (identifier: String?, error: String?) {
    let box = ResultBox()
    var identifier: String?
    PHPhotoLibrary.shared().performChanges({
        let request = PHAssetCreationRequest.forAsset()
        let photoOptions = PHAssetResourceCreationOptions()
        photoOptions.originalFilename = photo.lastPathComponent
        request.addResource(with: .photo, fileURL: photo, options: photoOptions)
        let videoOptions = PHAssetResourceCreationOptions()
        videoOptions.originalFilename = video.lastPathComponent
        request.addResource(with: .pairedVideo, fileURL: video, options: videoOptions)
        identifier = request.placeholderForCreatedAsset?.localIdentifier
    }, completionHandler: { success, error in
        box.finish(
            identifier: identifier,
            error: success ? nil : (error?.localizedDescription ?? "Photos 拒绝了写入请求")
        )
    })
    guard waitForCompletion(box) else {
        return (nil, "等待 Photos 写入结果超时")
    }
    let result = box.snapshot
    return (result.1, result.2)
}

let args = CommandLine.arguments
let command = args.count > 1 ? args[1] : "status"

if command == "status" {
    let status = PHPhotoLibrary.authorizationStatus(for: .addOnly)
    emit(["ok": true, "status": statusName(status)])
    exit(0)
}

if command == "import" {
    guard args.count == 4 else {
        emit(["ok": false, "error": "用法：livephoto-photoimport import <静图> <mov>"])
        exit(2)
    }
    let photo = URL(fileURLWithPath: args[2])
    let video = URL(fileURLWithPath: args[3])
    guard FileManager.default.fileExists(atPath: photo.path),
          FileManager.default.fileExists(atPath: video.path) else {
        emit(["ok": false, "error": "导入文件不存在"])
        exit(2)
    }

    var status = PHPhotoLibrary.authorizationStatus(for: .addOnly)
    if status == .notDetermined {
        status = requestAddAuthorization()
    }
    guard status == .authorized || status == .limited else {
        emit([
            "ok": false,
            "status": statusName(status),
            "error": "没有“照片”资料库写入权限（\(statusName(status))）"
        ])
        exit(3)
    }

    let result = importPair(photo: photo, video: video)
    if let error = result.error {
        emit(["ok": false, "status": statusName(status), "error": error])
        exit(4)
    }
    emit([
        "ok": true,
        "status": statusName(status),
        "identifier": result.identifier ?? ""
    ])
    exit(0)
}

if command == "check" {
    guard args.count == 4 else {
        emit(["ok": false, "error": "用法：livephoto-photoimport check <静图> <mov>"])
        exit(2)
    }
    let photo = URL(fileURLWithPath: args[2])
    let video = URL(fileURLWithPath: args[3])
    let box = ResultBox()
    _ = PHLivePhoto.request(
        withResourceFileURLs: [photo, video],
        placeholderImage: nil,
        targetSize: .zero,
        contentMode: .aspectFit
    ) { livePhoto, info in
        if let error = info[PHLivePhotoInfoErrorKey] as? NSError {
            box.finish(identifier: nil, error: error.localizedDescription)
            return
        }
        if let livePhoto = livePhoto {
            let degraded = (info[PHLivePhotoInfoIsDegradedKey] as? NSNumber)?.boolValue ?? false
            if !degraded {
                box.finish(
                    identifier: "\(Int(livePhoto.size.width))x\(Int(livePhoto.size.height))",
                    error: nil
                )
            }
        } else {
            box.finish(identifier: nil, error: "Photos 无法识别这对 Live Photo 资源")
        }
    }
    guard waitForCompletion(box, timeout: 60) else {
        emit(["ok": false, "error": "等待 Photos 校验 Live Photo 超时"])
        exit(4)
    }
    let result = box.snapshot
    if let error = result.2 {
        emit(["ok": false, "error": error])
        exit(4)
    }
    emit(["ok": true, "size": result.1 ?? ""])
    exit(0)
}

emit(["ok": false, "error": "未知命令：\(command)"])
exit(2)
