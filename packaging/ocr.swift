// One offline OCR process per batch. Only paths arrive on stdin; recognized text leaves
// through stdout. No network, model download, screen access, or persistent OCR files.
import Foundation
import Vision

let input = FileHandle.standardInput.readDataToEndOfFile()
do {
    let paths = try JSONDecoder().decode([String].self, from: input)
    var output: [String: String] = [:]
    for path in paths {
        autoreleasepool {
            let request = VNRecognizeTextRequest()
            request.recognitionLevel = .accurate
            request.usesLanguageCorrection = true
            if #available(macOS 13.0, *) {
                request.automaticallyDetectsLanguage = true
            }
            do {
                try VNImageRequestHandler(url: URL(fileURLWithPath: path)).perform([request])
                output[path] = (request.results ?? []).compactMap {
                    $0.topCandidates(1).first?.string
                }.joined(separator: "\n").prefix(6000).description
            } catch {
                output[path] = ""
                FileHandle.standardError.write(Data("Text recognition failed: \(error.localizedDescription)\n".utf8))
            }
        }
    }
    FileHandle.standardOutput.write(try JSONEncoder().encode(output))
} catch {
    FileHandle.standardError.write(Data("Invalid OCR input\n".utf8))
    exit(1)
}
