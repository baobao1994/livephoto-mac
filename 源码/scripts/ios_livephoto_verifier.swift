import Foundation
import Photos
import UIKit

@main
final class Verifier: UIResponder, UIApplicationDelegate, UIWindowSceneDelegate {

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        log("didFinishLaunching reached")
        let args = CommandLine.arguments
        guard args.count >= 3 else { finish(["ok": false, "error": "usage"]); return false }
        let stillURL = URL(fileURLWithPath: args[1])
        let videoURL = URL(fileURLWithPath: args[2])
        var report: [String: Any] = ["ok": false]

        // 1) 直接创建配对资源，落进系统相册
        let created = DispatchSemaphore(value: 0)
        var assetLocalIdentifier = ""
        PHPhotoLibrary.shared().performChanges({
            let request = PHAssetCreationRequest.forAsset()
            request.addResource(with: .photo, fileURL: stillURL, options: nil)
            request.addResource(with: .pairedVideo, fileURL: videoURL, options: nil)
            assetLocalIdentifier = request.placeholderForCreatedAsset?.localIdentifier ?? ""
        }) { success, error in
            report["asset_created"] = success
            if let error = error { report["asset_error"] = error.localizedDescription }
            created.signal()
        }
        if created.wait(timeout: .now() + 60) == .timedOut {
            report["asset_created"] = false
            report["asset_error"] = "写入相册超时"
        }

        // 2) 关键判据：系统相册认不认它是实况照片
        if report["asset_created"] as? Bool == true {
            let fetched = DispatchSemaphore(value: 0)
            let options = PHFetchOptions()
            options.predicate = NSPredicate(format: "localIdentifier == %@", assetLocalIdentifier)
            let assets = PHAsset.fetchAssets(with: options)
            report["local_identifier"] = assetLocalIdentifier
            if let asset = assets.firstObject {
                report["media_subtypes"] = asset.mediaSubtypes.rawValue
                report["is_live_photo"] = asset.mediaSubtypes.contains(.photoLive)
                report["duration"] = asset.duration
                report["pixel_width"] = asset.pixelWidth
                report["pixel_height"] = asset.pixelHeight
                report["creation_date"] = asset.creationDate?.description ?? ""
                // 资源清单：确认系统把 MOV 收成配对视频而不是普通视频
                var kinds: [String] = []
                PHAssetResource.assetResources(for: asset).forEach { resource in
                    kinds.append("\(resource.type.rawValue):\(resource.originalFilename)")
                }
                report["resources"] = kinds
                report["ok"] = asset.mediaSubtypes.contains(.photoLive)
            } else {
                report["error"] = "相册里找不到刚创建的资产"
            }
            fetched.signal()
            _ = fetched.wait(timeout: .now() + 10)
        }
        finish(report)
        return false
    }

    func application(
        _ application: UIApplication,
        configurationForConnecting connectingSceneSession: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        UISceneConfiguration(name: "Default Configuration", sessionRole: connectingSceneSession.role)
    }

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options: UIScene.ConnectionOptions) {
        log("scene willConnect reached")
    }

    private func log(_ text: String) {
        let url = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("log.txt")
        let line = text + "\n"
        if let data = line.data(using: .utf8) {
            if let handle = try? FileHandle(forWritingTo: url) {
                handle.seekToEndOfFile(); handle.write(data); try? handle.close()
            } else {
                try? data.write(to: url)
            }
        }
        print("VPLOG " + text)
    }

    private func finish(_ report: [String: Any]) {
        let target = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("result.json")
        if let data = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: target)
        }
        log("finished")
        fflush(stdout)
        Thread.sleep(forTimeInterval: 5)
        exit(0)
    }
}
