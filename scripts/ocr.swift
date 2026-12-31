import Foundation
import Vision

// Each argument is an image that was validated and stored by the media pipeline.
for path in CommandLine.arguments.dropFirst() {
    autoreleasepool {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["zh-Hans", "en-US"]
        request.usesLanguageCorrection = true
        let handler = VNImageRequestHandler(url: URL(fileURLWithPath: path))
        var lines = [String]()
        do {
            try handler.perform([request])
            for observation in request.results ?? [] {
                if let candidate = observation.topCandidates(1).first, candidate.confidence > 0.25 {
                    lines.append(candidate.string)
                }
            }
        } catch {
            lines = []
        }
        if let data = try? JSONEncoder().encode(lines) {
            print(String(decoding: data, as: UTF8.self))
        }
    }
}
