import AppKit
import ScreenCaptureKit
import AVFoundation
import AVKit

// The Qt event loop runs on the AppKit main thread. Only the recording delegates
// arrive on foreign queues; marshal them back before publishing a state change.
@MainActor
@objc(NiceShotMovie)
final class Movie: NSObject, SCRecordingOutputDelegate, SCStreamDelegate {
    @objc var recordingFPS: Int32 = 30
    @objc private(set) var phase = "idle"
    @objc private(set) var failure = ""
    @objc private(set) var duration = 0.0
    @objc private(set) var poster: Data?
    private var stream: SCStream?
    private var output: SCRecordingOutput?
    private var player: AVPlayer?
    private var view: AVPlayerView?
    private var file: URL?
    private var observer: NSKeyValueObservation?

    @objc(start:display:rect:width:height:cursor:)
    func start(_ path: String, display: UInt32, rect: CGRect, width: Int, height: Int, cursor: Bool) {
        begin(path, display: display, rect: rect, width: width, height: height, cursor: cursor)
    }

    @objc(start:window:owner:cursor:)
    func startWindow(_ path: String, window: UInt32, owner: Int32, cursor: Bool) {
        begin(path, display: 0, rect: .zero, width: 0, height: 0, cursor: cursor, target: (window, owner))
    }

    private func begin(_ path: String, display: UInt32, rect: CGRect, width: Int, height: Int,
                       cursor: Bool, target: (UInt32, Int32)? = nil) {
        phase = "starting"
        let url = URL(fileURLWithPath: path)
        file = url
        Task {
            do {
                let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
                guard phase == "starting" else { return }
                let config = SCStreamConfiguration()
                let filter: SCContentFilter
                if let (id, pid) = target {
                    guard let window = content.windows.first(where: {
                        $0.windowID == id && $0.owningApplication?.processID == pid
                    }) else { throw CocoaError(.fileNoSuchFile) }
                    filter = SCContentFilter(desktopIndependentWindow: window)
                    let scale = CGFloat(filter.pointPixelScale)
                    let w = filter.contentRect.width * scale
                    let h = filter.contentRect.height * scale
                    guard min(w, h) >= 16 else { throw CocoaError(.fileReadCorruptFile) }
                    let factor = min(1, 3840 / max(w, h), 2160 / min(w, h))
                    config.width = max(16, Int(w * factor) / 2 * 2)
                    config.height = max(16, Int(h * factor) / 2 * 2)
                    config.ignoreShadowsSingleWindow = true
                } else {
                    guard let screen = content.displays.first(where: { $0.displayID == display }) else {
                        throw CocoaError(.fileNoSuchFile)
                    }
                    let own = content.applications.filter { $0.processID == ProcessInfo.processInfo.processIdentifier }
                    filter = SCContentFilter(display: screen, excludingApplications: own, exceptingWindows: [])
                    config.sourceRect = rect
                    config.width = width
                    config.height = height
                }
                config.minimumFrameInterval = CMTime(value: 1, timescale: recordingFPS == 60 ? 60 : 30)
                config.showsCursor = cursor
                config.capturesAudio = false
                let settings = SCRecordingOutputConfiguration()
                settings.outputURL = url
                settings.videoCodecType = .h264
                settings.outputFileType = .mp4
                let sink = SCRecordingOutput(configuration: settings, delegate: self)
                let capture = SCStream(filter: filter, configuration: config, delegate: self)
                stream = capture
                output = sink
                try capture.addRecordingOutput(sink)
                try await capture.startCapture()
            } catch { fail(error) }
        }
    }

    @objc func stop() {
        guard phase == "recording", let stream else { return }
        phase = "stopping"
        Task {
            do { try await stream.stopCapture() }
            catch { if phase == "stopping" { fail(error) } }
        }
    }

    private func fail(_ error: Error) {
        guard phase != "failed" && phase != "closed" else { return }
        failure = error.localizedDescription
        phase = "failed"
        releaseStream()
    }

    private func releaseStream() {
        if let stream { stream.stopCapture(completionHandler: nil) }
        stream = nil
        output = nil
    }

    nonisolated func recordingOutputDidStartRecording(_ recordingOutput: SCRecordingOutput) {
        Task { @MainActor in
            if phase == "starting" { phase = "recording" }
        }
    }

    nonisolated func recordingOutput(_ recordingOutput: SCRecordingOutput, didFailWithError error: Error) {
        Task { @MainActor in fail(error) }
    }

    nonisolated func stream(_ stream: SCStream, didStopWithError error: Error) {
        Task { @MainActor in
            if self.stream === stream { fail(error) }
        }
    }

    nonisolated func recordingOutputDidFinishRecording(_ recordingOutput: SCRecordingOutput) {
        Task { @MainActor in
            guard output === recordingOutput, let file else { return }
            stream = nil
            output = nil
            prepare(file.path, thumbnail: true)
        }
    }

    @objc func prepare(_ path: String, thumbnail: Bool) {
        phase = "loading"
        let item = AVPlayerItem(url: URL(fileURLWithPath: path))
        player = AVPlayer(playerItem: item)
        player?.actionAtItemEnd = .pause
        observer = item.observe(\.status, options: [.initial, .new]) { [weak self] item, _ in
            Task { @MainActor in
                guard let self, self.phase == "loading" else { return }
                if item.status == .failed {
                    self.fail(item.error ?? CocoaError(.fileReadCorruptFile))
                } else if item.status == .readyToPlay {
                    let seconds = item.duration.seconds
                    guard seconds.isFinite && seconds > 0 else {
                        self.fail(CocoaError(.fileReadCorruptFile))
                        return
                    }
                    self.duration = seconds
                    if thumbnail {
                        // Only generate a poster on initial capture, never on reopen.
                        let generator = AVAssetImageGenerator(asset: item.asset)
                        generator.maximumSize = CGSize(width: 960, height: 540)
                        generator.appliesPreferredTrackTransform = true
                        if let frame = try? await generator.image(at: .zero),
                           self.phase == "loading" {
                            let bitmap = NSBitmapImageRep(cgImage: frame.image)
                            self.poster = bitmap.representation(using: .png, properties: [:])
                        }
                    }
                    if self.phase == "loading" { self.phase = "ready" }
                }
            }
        }
    }

    @objc func attach(_ parent: NSView) {
        let preview = AVPlayerView(frame: parent.bounds)
        preview.controlsStyle = .none
        preview.autoresizingMask = [.width, .height]
        preview.player = player
        parent.addSubview(preview)
        view = preview
    }

    @objc func position() -> Double { player?.currentTime().seconds ?? 0 }
    @objc func playing() -> Bool { (player?.rate ?? 0) != 0 }
    @objc func pause() { player?.pause() }

    @objc func seek(_ seconds: Double) {
        player?.pause()
        player?.currentItem?.forwardPlaybackEndTime = .invalid
        player?.seek(to: CMTime(seconds: seconds, preferredTimescale: 600),
                     toleranceBefore: .zero, toleranceAfter: .zero)
    }

    @objc func step(_ count: Int) {
        pause()
        player?.currentItem?.forwardPlaybackEndTime = .invalid
        player?.currentItem?.step(byCount: count)
    }

    @objc private(set) var frame: Data?

    @objc func extractFrame() {
        guard phase == "ready", let item = player?.currentItem else { return }
        pause()
        phase = "extracting"
        let time = min(item.currentTime(), item.duration - CMTime(value: 1, timescale: 60000))
        let generator = AVAssetImageGenerator(asset: item.asset)
        generator.appliesPreferredTrackTransform = true
        generator.requestedTimeToleranceBefore = .zero
        generator.requestedTimeToleranceAfter = .zero
        Task {
            do {
                let result = try await generator.image(at: time)
                guard phase == "extracting" else { return }
                let bitmap = NSBitmapImageRep(cgImage: result.image)
                frame = bitmap.representation(using: .png, properties: [:])
                phase = "extracted"
            } catch {
                guard phase == "extracting" else { return }
                failure = error.localizedDescription
                phase = "frameFailed"
            }
        }
    }

    @objc func play(_ end: Double) {
        player?.currentItem?.forwardPlaybackEndTime = CMTime(seconds: end, preferredTimescale: 600)
        player?.play()
    }

    @objc(export:start:end:)
    func export(_ path: String, start: Double, end: Double) {
        guard phase == "ready" else { return }
        pause()
        guard let asset = player?.currentItem?.asset,
              let session = AVAssetExportSession(asset: asset, presetName: AVAssetExportPresetHighestQuality)
        else { failure = CocoaError(.fileWriteUnknown).localizedDescription; phase = "exportFailed"; return }
        phase = "exporting"
        session.timeRange = CMTimeRange(start: CMTime(seconds: start, preferredTimescale: 600),
                                        end: CMTime(seconds: end, preferredTimescale: 600))
        Task {
            do {
                try await session.export(to: URL(fileURLWithPath: path), as: .mp4)
                phase = "saved"
            } catch {
                failure = error.localizedDescription
                phase = "exportFailed"
            }
        }
    }

    @objc func resetOperation() { frame = nil; phase = "ready" }

    @objc func close() {
        phase = "closed"
        observer = nil
        view?.player = nil
        view?.removeFromSuperview()
        view = nil
        player?.pause()
        player = nil
        releaseStream()
    }
}
