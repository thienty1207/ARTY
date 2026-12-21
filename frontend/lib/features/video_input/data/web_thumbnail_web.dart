import 'dart:async';
import 'dart:js_interop';
import 'dart:math' as math;

import 'package:arty/features/video_input/application/video_ports.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';

/// Longest side of a thumbnail in pixels: enough for a small tile on a dense screen.
const _longestSide = 320;

/// How long all of it (open, seek, encode) may take before the stand-in is used instead. Well
/// inside the controller's limit on a probe, which includes this.
const _timeout = Duration(seconds: 10);

extension type _Video(JSObject _) implements JSObject {
  external set muted(bool value);
  external set playsInline(bool value);
  external set preload(String value);
  external set src(String value);
  external set currentTime(double value);
  external double get duration;
  external int get videoWidth;
  external int get videoHeight;
  external set onloadeddata(JSFunction? listener);
  external set onseeked(JSFunction? listener);
  external set onerror(JSFunction? listener);
  external void removeAttribute(String name);
  external void load();
}

extension type _Canvas(JSObject _) implements JSObject {
  external set width(int value);
  external set height(int value);
  external _Context? getContext(String type);
  external void toBlob(JSFunction callback, String type, double quality);
}

extension type _Context(JSObject _) implements JSObject {
  external void drawImage(JSObject image, int x, int y, int width, int height);
}

@JS('document.createElement')
external JSObject _createElement(String tag);

@JS('URL.createObjectURL')
external String _createObjectURL(JSObject blob);

/// One frame of the chosen video as a small JPEG behind a new `blob:` URL, or `null` when the
/// browser cannot provide one. Everything happens in the page: the browser reads the file by its
/// object URL, so the video is neither copied into Dart memory nor sent anywhere. The browser
/// applies the rotation of the file itself. The caller owns the returned URL.
Future<ThumbnailRef?> captureWebThumbnail(
  String url, {
  CancelToken? cancel,
}) async {
  final video = _Video(_createElement('video'))
    ..muted = true
    ..playsInline = true
    ..preload = 'auto';
  final loaded = Completer<bool>();
  final seeked = Completer<bool>();
  void settle(Completer<bool> c, bool value) {
    if (!c.isCompleted) c.complete(value);
  }

  void giveUp() {
    settle(loaded, false);
    settle(seeked, false);
  }

  video
    ..onerror = ((JSAny? _) => giveUp()).toJS
    ..onloadeddata = ((JSAny? _) => settle(loaded, true)).toJS
    ..onseeked = ((JSAny? _) => settle(seeked, true)).toJS;
  cancel?.onCancel(giveUp);
  final spent = Stopwatch()..start();
  Duration left() => _timeout - spent.elapsed;
  try {
    video.src = url;
    if (!await loaded.future.timeout(left())) return null;
    // A little way in: the very first frame is often black.
    final duration = video.duration;
    video.currentTime = duration.isFinite ? math.min(1, duration / 2) : 0;
    if (!await seeked.future.timeout(left())) return null;
    final width = video.videoWidth;
    final height = video.videoHeight;
    if (width <= 0 || height <= 0) return null;
    final scale = math.min(1.0, _longestSide / math.max(width, height));
    final targetWidth = math.max(1, (width * scale).round());
    final targetHeight = math.max(1, (height * scale).round());
    final canvas = _Canvas(_createElement('canvas'))
      ..width = targetWidth
      ..height = targetHeight;
    final context = canvas.getContext('2d');
    if (context == null) return null;
    context.drawImage(video, 0, 0, targetWidth, targetHeight);
    final encoded = Completer<JSObject?>();
    canvas.toBlob(
      ((JSObject? blob) => encoded.complete(blob)).toJS,
      'image/jpeg',
      0.8,
    );
    final blob = await encoded.future.timeout(left());
    if (blob == null || (cancel?.isCancelled ?? false)) return null;
    return ThumbnailRef(
      filePath: _createObjectURL(blob),
      width: targetWidth,
      height: targetHeight,
    );
  } on Object {
    return null; // no frame is not an error for the user; the text could hold a URL
  } finally {
    video
      ..onerror = null
      ..onloadeddata = null
      ..onseeked = null
      ..removeAttribute('src')
      ..load(); // lets the decoder go
  }
}
