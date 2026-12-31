// Source of the typed bridge between Dart and the Android pose engine (SPEC-003, ADR-033).
// Regenerate with:  dart run pigeon --input pigeons/pose_session.dart
// Native knows pictures and the model; Dart decides whom to follow. Only numbers cross the bridge,
// and one compressed preview picture for the screens: never a raw frame, never Base64.
import 'package:pigeon/pigeon.dart';

@ConfigurePigeon(
  PigeonOptions(
    dartOut: 'lib/platform/pose_session_api.g.dart',
    dartOptions: DartOptions(),
    kotlinOut:
        'android/pose_engine/src/main/kotlin/app/arty/pose/PoseSessionApi.g.kt',
    kotlinOptions: KotlinOptions(package: 'app.arty.pose'),
    dartPackageName: 'arty',
  ),
)
/// A clip that was checked and whose first frame was decoded.
class OpenedClip {
  OpenedClip({
    required this.width,
    required this.height,
    required this.rotationDegrees,
    required this.sourceTimesUs,
    this.declaredDurationUs,
    required this.mimeType,
    required this.decoderName,
  });

  /// Pixels of the upright picture: what every region, position and landmark is measured in.
  int width;
  int height;

  /// The clockwise turn that made the stored picture upright.
  int rotationDegrees;

  /// The container's presentation time of every frame, in the order they are shown.
  Int64List sourceTimesUs;

  /// From the first frame to the end of the video track; null when the file does not say.
  int? declaredDurationUs;
  String mimeType;
  String decoderName;
}

/// Whole pixels of the upright picture, inside it.
class PixelRegion {
  PixelRegion({
    required this.left,
    required this.top,
    required this.width,
    required this.height,
  });

  int left;
  int top;
  int width;
  int height;
}

/// What the model saw in one region.
class SeenPoses {
  SeenPoses({required this.poses});

  /// Each pose is 33 landmarks of x, y, z, visibility, presence, one after the other. x and y are
  /// shares of the whole upright picture whatever the region was, z is a share of its width. NaN
  /// where the model gave no number. Nothing is judged: a point guessed outside the region is there.
  List<Float64List> poses;
}

/// One frame for the screens, and who is in it.
class ShownPicture {
  ShownPicture({
    required this.jpeg,
    required this.width,
    required this.height,
    required this.sourceTimeUs,
    required this.seen,
  });

  /// Only in memory.
  Uint8List jpeg;

  /// Pixels of [jpeg], not of the clip.
  int width;
  int height;
  int sourceTimeUs;

  /// In the whole picture, before it was made smaller.
  SeenPoses seen;
}

/// What the numbers of a following are made with.
class FollowingStarted {
  FollowingStarted({
    required this.modelId,
    required this.modelVersion,
    required this.modelSha256,
    required this.runtime,
    required this.runtimeVersion,
    required this.maxPoses,
    required this.decoderName,
    required this.decoderVersion,
  });

  String modelId;
  String modelVersion;
  String modelSha256;
  String runtime;
  String runtimeVersion;

  /// The most poses the model gives for one region.
  int maxPoses;
  String decoderName;
  String decoderVersion;
}

/// The frame that is held now.
class NextFrame {
  NextFrame({
    required this.index,
    required this.sourceTimeUs,
    required this.asListed,
    required this.converter,
  });

  int index;

  /// The decoder's presentation time.
  int sourceTimeUs;

  /// Whether `OpenedClip.sourceTimesUs[index]` is the same time. When it is not, or when the frames
  /// end before that list does, the decoder gave other frames than the file states.
  bool asListed;

  /// The code that turned this frame into colours: `libyuv` or `kotlin`.
  String converter;
}

/// Every error has a stable code and, as details, a cause that was proven or null. Never a path or
/// free text. `cancelled` answers every call that was open when [cancel] or [close] came.
@HostApi()
abstract class PoseSessionHostApi {
  /// Checks the file, lists the times of its frames and decodes the first one. No model is loaded.
  /// After an error there is nothing to close.
  @asyncCallback
  OpenedClip open(String sessionId, String path);

  /// Frame [index] of `sourceTimesUs` as a JPEG whose longer side is at most [maxSide], and the poses
  /// that [variant] (`lite` or `full`) sees in the whole picture. Works during a following of the
  /// same session, which it does not disturb.
  @asyncCallback
  ShownPicture showFrame(
    String sessionId,
    int index,
    int maxSide,
    String variant,
  );

  /// Loads the model and puts the decoder before the first frame. `busy` while another session is
  /// followed. A following ends after the last frame, with [cancel] or [close], and with any error.
  @asyncCallback
  FollowingStarted startFollowing(String sessionId, String variant);

  /// Decodes the next frame and holds it; null after the last.
  @asyncCallback
  NextFrame? next(String sessionId);

  /// What the model sees in 1 to 4 regions of the held frame, each by itself, in the order asked.
  @asyncCallback
  List<SeenPoses> look(String sessionId, List<PixelRegion> regions);

  /// Red, green and blue of the held frame at up to 3200 positions `x, y, x, y, ...`. A position
  /// beyond the picture counts as the nearest one in it.
  @asyncCallback
  Uint8List colours(String sessionId, Int32List xy);

  /// Returns at once. Open calls of the session answer `cancelled`, the running one at its next safe
  /// point, and a following ends. The clip stays open, unless it was still being opened.
  void cancel(String sessionId);

  /// Cancels, and then releases everything. An unknown or closed session is no error.
  @asyncCallback
  void close(String sessionId);
}
