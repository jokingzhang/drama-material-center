// JXA bridge to macOS Vision. Only paths to extracted JPEGs are passed in.
ObjC.import("Vision");
ObjC.import("CoreGraphics");

function run(paths) {
  const read = $.VNRecognizeTextRequest.new;
  read.regionOfInterest = $.CGRectMake(0, 0, 1, 0.30);
  read.recognitionLanguages = ["zh-Hans", "en-US"];
  read.recognitionLevel = $.VNRequestTextRecognitionLevelAccurate;
  const queue = $.NSArray.arrayWithObject(read);

  const subtitles = paths.map(function (path) {
    const data = $.NSData.dataWithContentsOfFile(path);
    const detector = $.VNImageRequestHandler.alloc.initWithDataOptions(data, $.NSDictionary.new);
    const error = Ref();
    if (!detector.performRequestsError(queue, error)) throw Error("Vision OCR unavailable");
    return read.results.js.map(function (line) {
      return line.topCandidates(1).firstObject.string.js;
    }).join(" ");
  });
  return JSON.stringify(subtitles);
}
