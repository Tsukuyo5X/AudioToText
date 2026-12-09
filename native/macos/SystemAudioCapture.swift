import AudioToolbox
import CoreAudio
import CoreMedia
import Foundation
import ScreenCaptureKit

/// Native system-audio capture for AudioToText.
/// stdout is mono little-endian float32. Status lines go to stderr.
/// `--list` prints `DISPLAY <index> <width>x<height>` and exits.

final class StreamDelegate: NSObject, SCStreamDelegate {
    func stream(_ stream: SCStream, didStopWithError error: Error) {
        emit("ERROR Capture stopped: \(error.localizedDescription)")
        exit(3)
    }
}

final class AudioOutput: NSObject, SCStreamOutput {
    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, CMSampleBufferIsValid(sampleBuffer) else { return }
        guard let format = CMSampleBufferGetFormatDescription(sampleBuffer),
              let asbdPointer = CMAudioFormatDescriptionGetStreamBasicDescription(format) else { return }
        let asbd = asbdPointer.pointee
        let channels = max(1, Int(asbd.mChannelsPerFrame))
        let frames = Int(CMSampleBufferGetNumSamples(sampleBuffer))
        guard frames > 0, frames < 1_000_000 else { return }

        let numBuffers = max(channels, 1)
        let listSize = MemoryLayout<AudioBufferList>.size + max(0, numBuffers - 1) * MemoryLayout<AudioBuffer>.size
        let audioBuffers = AudioBufferList.allocate(maximumBuffers: numBuffers)
        defer { free(audioBuffers.unsafeMutablePointer) }
        var blockBuffer: CMBlockBuffer?
        let status = CMSampleBufferGetAudioBufferListWithRetainedBlockBuffer(
            sampleBuffer,
            bufferListSizeNeededOut: nil,
            bufferListOut: audioBuffers.unsafeMutablePointer,
            bufferListSize: listSize,
            blockBufferAllocator: nil,
            blockBufferMemoryAllocator: nil,
            flags: kCMSampleBufferFlag_AudioBufferList_Assure16ByteAlignment,
            blockBufferOut: &blockBuffer
        )
        guard status == noErr else { return }

        var mono = [Float](repeating: 0, count: frames)
        let isFloat = asbd.mFormatFlags & kAudioFormatFlagIsFloat != 0
        let nonInterleaved = asbd.mFormatFlags & kAudioFormatFlagIsNonInterleaved != 0
        let bits = Int(asbd.mBitsPerChannel)

        if isFloat && !nonInterleaved {
            guard let data = audioBuffers.first?.mData?.assumingMemoryBound(to: Float.self) else { return }
            let stride = max(channels, 1)
            let available = Int(audioBuffers.first?.mDataByteSize ?? 0) / MemoryLayout<Float>.size
            let count = min(frames, available / stride)
            for index in 0..<count {
                var sum: Float = 0
                let used = min(2, channels)
                for channel in 0..<used {
                    sum += data[index * stride + channel]
                }
                mono[index] = sum / Float(used)
            }
        } else if isFloat && nonInterleaved {
            var used = 0
            for buffer in audioBuffers.prefix(2) {
                guard let data = buffer.mData?.assumingMemoryBound(to: Float.self) else { continue }
                let count = min(frames, Int(buffer.mDataByteSize) / MemoryLayout<Float>.size)
                for index in 0..<count {
                    mono[index] += data[index]
                }
                used += 1
            }
            guard used > 0 else { return }
            let scale = 1 / Float(used)
            for index in 0..<frames {
                mono[index] *= scale
            }
        } else if bits == 16 {
            guard let data = audioBuffers.first?.mData?.assumingMemoryBound(to: Int16.self) else { return }
            let stride = max(channels, 1)
            let available = Int(audioBuffers.first?.mDataByteSize ?? 0) / MemoryLayout<Int16>.size
            let count = min(frames, available / stride)
            for index in 0..<count {
                var sum: Float = 0
                let used = min(2, channels)
                for channel in 0..<used {
                    sum += Float(data[index * stride + channel]) / 32768
                }
                mono[index] = sum / Float(used)
            }
        } else {
            return
        }

        mono.withUnsafeBytes { raw in
            if let base = raw.baseAddress, raw.count > 0 {
                FileHandle.standardOutput.write(Data(bytes: base, count: raw.count))
            }
        }
    }
}

final class DiscardOutput: NSObject, SCStreamOutput {
    func stream(_ stream: SCStream, didOutputSampleBuffer sampleBuffer: CMSampleBuffer, of type: SCStreamOutputType) {}
}

@main
struct SystemAudioCapture {
    static func main() async {
        var listOnly = false
        var displayIndex = 0
        var arguments = Array(CommandLine.arguments.dropFirst())
        while let argument = arguments.first {
            arguments.removeFirst()
            if argument == "--list" {
                listOnly = true
            } else if argument == "--display", let value = arguments.first, let parsed = Int(value) {
                displayIndex = parsed
                arguments.removeFirst()
            }
        }

        do {
            let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
            if content.displays.isEmpty {
                fail("No display is available for system audio capture.")
            }
            if listOnly {
                for (index, display) in content.displays.enumerated() {
                    let line = "DISPLAY \(index) \(display.width)x\(display.height)\n"
                    FileHandle.standardOutput.write(Data(line.utf8))
                }
                exit(0)
            }
            guard displayIndex >= 0, displayIndex < content.displays.count else {
                fail("That display is no longer available. Click Refresh.")
            }
            let display = content.displays[displayIndex]
            let configuration = SCStreamConfiguration()
            configuration.capturesAudio = true
            configuration.excludesCurrentProcessAudio = true
            configuration.sampleRate = 48000
            configuration.channelCount = 2
            configuration.width = 2
            configuration.height = 2
            configuration.minimumFrameInterval = CMTime(value: 1, timescale: 1)
            configuration.showsCursor = false
            configuration.queueDepth = 3

            let filter = SCContentFilter(display: display, excludingWindows: [])
            let delegate = StreamDelegate()
            let audio = AudioOutput()
            let video = DiscardOutput()
            let stream = SCStream(filter: filter, configuration: configuration, delegate: delegate)
            let audioQueue = DispatchQueue(label: "audiototext.audio")
            let videoQueue = DispatchQueue(label: "audiototext.video")
            try stream.addStreamOutput(video, type: .screen, sampleHandlerQueue: videoQueue)
            try stream.addStreamOutput(audio, type: .audio, sampleHandlerQueue: audioQueue)
            emit("READY rate=48000 channels=1 encoding=f32le")
            try await stream.startCapture()
            // Keep the objects alive for the life of the process.
            withExtendedLifetime((stream, delegate, audio, video, audioQueue, videoQueue)) {
                dispatchMain()
            }
        } catch {
            let description = error.localizedDescription
            if description.localizedCaseInsensitiveContains("declined")
                || description.localizedCaseInsensitiveContains("permission")
                || description.localizedCaseInsensitiveContains("not authorized")
                || description.localizedCaseInsensitiveContains("tcc") {
                fail("Screen Recording permission was denied. \(description)")
            }
            fail(description)
        }
    }
}

func emit(_ message: String) {
    FileHandle.standardError.write(Data((message + "\n").utf8))
}

func fail(_ message: String) -> Never {
    emit("ERROR \(message)")
    exit(2)
}
