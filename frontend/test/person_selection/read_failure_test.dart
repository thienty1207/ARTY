import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:flutter_test/flutter_test.dart';

/// Every code of the reader, and every code with the cause that proves more. Written out from the
/// packet's list and SPEC-003 section 3, not from the mapping.
const _table = <(String, ReadCause?, UnreadableReason?)>[
  ('file_missing', null, UnreadableReason.fileGone),
  ('file_missing', ReadCause.permission, UnreadableReason.noPermission),
  ('file_empty', null, UnreadableReason.notAVideo),
  ('file_too_large', null, UnreadableReason.tooLarge),
  ('unsupported_container', null, UnreadableReason.notAVideo),
  ('not_a_video', null, UnreadableReason.notAVideo),
  ('not_a_video', ReadCause.permission, UnreadableReason.noPermission),
  ('no_video_track', null, UnreadableReason.notAVideo),
  ('decode_unsupported', null, UnreadableReason.format),
  ('decode_unsupported', ReadCause.tenBit, UnreadableReason.tenBit),
  (
    'decode_unsupported',
    ReadCause.decoderUnavailable,
    UnreadableReason.decoderBusy,
  ),
  ('unsupported_pixel_format', null, UnreadableReason.colours),
  ('unsupported_pixel_format', ReadCause.hdrTransfer, UnreadableReason.hdr),
  ('unsupported_pixel_format', ReadCause.wideColour, UnreadableReason.colours),
  ('unsupported_pixel_aspect', null, UnreadableReason.pictureShape),
  ('unsupported_rotation', null, UnreadableReason.pictureShape),
  ('unsupported_size_change', null, UnreadableReason.pictureShape),
  ('clip_too_long', null, UnreadableReason.tooLong),
  // Within the length limit, only an unusual frame rate gives this many frames.
  ('too_many_frames', null, UnreadableReason.format),
  ('duration_invalid', null, UnreadableReason.badLength),
  ('no_frames', null, UnreadableReason.noFrames),
  ('decode_failed', null, UnreadableReason.damaged),
  ('decode_failed', ReadCause.cutOff, UnreadableReason.cutOff),
  ('decode_failed', ReadCause.decoderUnavailable, UnreadableReason.decoderBusy),
  ('decode_stalled', null, UnreadableReason.tooSlow),
  ('timeout', null, UnreadableReason.tooSlow),
  ('engine_missing', null, UnreadableReason.appFault),
  ('convert_failed', null, UnreadableReason.appFault),
  ('converter_unknown', null, UnreadableReason.appFault),
  ('model_unknown', null, UnreadableReason.appFault),
  ('model_missing', null, UnreadableReason.appFault),
  ('model_size_mismatch', null, UnreadableReason.appFault),
  ('model_checksum_mismatch', null, UnreadableReason.appFault),
  ('model_load_failed', null, UnreadableReason.appFault),
  ('inference_failed', null, UnreadableReason.appFault),
  ('cancelled', null, null),
];

void main() {
  for (final (code, cause, reason) in _table) {
    test('$code${cause == null ? '' : ' + ${cause.name}'} is '
        '${reason?.name ?? 'no error'}', () {
      expect(unreadableReasonFor(ClipReadFailure(code, cause: cause)), reason);
    });
  }

  test('a code nobody knows is the general reason, whatever the cause', () {
    for (final cause in [null, ...ReadCause.values]) {
      expect(
        unreadableReasonFor(ClipReadFailure('runtime_boom', cause: cause)),
        UnreadableReason.other,
        reason: '$cause',
      );
    }
  });

  test('a cause on a code that cannot prove it is ignored', () {
    for (final (code, plain) in [
      for (final (code, cause, reason) in _table)
        if (cause == null) (code, reason),
    ]) {
      for (final cause in ReadCause.values) {
        if (_table.any((row) => row.$1 == code && row.$2 == cause)) continue;
        expect(
          unreadableReasonFor(ClipReadFailure(code, cause: cause)),
          plain,
          reason: '$code + ${cause.name}',
        );
      }
    }
  });

  test('HDR and 10-bit are named only when proven', () {
    final hdr = [
      for (final code in {for (final row in _table) row.$1})
        for (final cause in [null, ...ReadCause.values])
          if (unreadableReasonFor(ClipReadFailure(code, cause: cause)) ==
              UnreadableReason.hdr)
            (code, cause),
    ];
    expect(hdr, [('unsupported_pixel_format', ReadCause.hdrTransfer)]);
  });

  test('what each reason offers: another video, another try, or both', () {
    const both = [
      UnreadableReason.damaged,
      UnreadableReason.decoderBusy,
      UnreadableReason.tooSlow,
    ];
    for (final reason in UnreadableReason.values) {
      expect(
        (reason.canRetry, reason.canReplace),
        switch (reason) {
          UnreadableReason.appFault => (true, false),
          _ when both.contains(reason) => (true, true),
          _ => (false, true),
        },
        reason: reason.name,
      );
    }
  });
}
