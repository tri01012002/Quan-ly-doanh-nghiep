// encode <thư mục ảnh %05d.jpg> <số khung/giây> <file.mp4> [rộng] [bit/giây]: ghép ảnh thành video H.264, không cần ffmpeg.
import AVFoundation
import CoreGraphics
import ImageIO
let a = CommandLine.arguments, dir = a[1], fps = Int32(a[2])!, out = URL(fileURLWithPath: a[3])
try? FileManager.default.removeItem(at: out)
let files = try! FileManager.default.contentsOfDirectory(atPath: dir).filter { $0.hasSuffix(".jpg") }.sorted()
func load(_ f: String) -> CGImage { CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(URL(fileURLWithPath: dir + "/" + f) as CFURL, nil)!, 0, nil)! }
let first = load(files[0]), w = a.count > 4 ? Int(a[4])! : first.width, h = first.height * w / first.width / 2 * 2, rate = a.count > 5 ? Int(a[5])! : 6_000_000
let writer = try! AVAssetWriter(outputURL: out, fileType: .mp4)
writer.shouldOptimizeForNetworkUse = true
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: w, AVVideoHeightKey: h,
  AVVideoColorPropertiesKey: [AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2, AVVideoTransferFunctionKey: AVVideoTransferFunction_ITU_R_709_2, AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2],
  AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: rate, AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel, AVVideoMaxKeyFrameIntervalKey: Int(fps) * 2]])
let ad = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA, kCVPixelBufferWidthKey as String: w, kCVPixelBufferHeightKey as String: h])
writer.add(input); writer.startWriting(); writer.startSession(atSourceTime: .zero)
for (n, f) in files.enumerated() {
  while !input.isReadyForMoreMediaData { usleep(2000) }
  autoreleasepool {
    var pb: CVPixelBuffer?; CVPixelBufferPoolCreatePixelBuffer(nil, ad.pixelBufferPool!, &pb)
    CVPixelBufferLockBaseAddress(pb!, [])
    let c = CGContext(data: CVPixelBufferGetBaseAddress(pb!), width: w, height: h, bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(pb!), space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
    c.interpolationQuality = .high
    c.draw(load(f), in: CGRect(x: 0, y: 0, width: w, height: h))
    CVPixelBufferUnlockBaseAddress(pb!, [])
    ad.append(pb!, withPresentationTime: CMTime(value: CMTimeValue(n), timescale: fps))
  }
}
input.markAsFinished(); let s = DispatchSemaphore(value: 0); writer.finishWriting { s.signal() }; s.wait()
// Hệ thống để lại tệp tạm "<tên>.sb-..." cạnh file video: dọn đi.
let home = out.deletingLastPathComponent()
for f in (try? FileManager.default.contentsOfDirectory(atPath: home.path)) ?? [] where f.hasPrefix(out.lastPathComponent + ".sb-") { try? FileManager.default.removeItem(at: home.appendingPathComponent(f)) }
print(writer.status == .completed ? "OK \(files.count) khung \(w)x\(h)" : "LỖI \(String(describing: writer.error))")
