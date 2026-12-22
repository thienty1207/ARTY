import 'package:arty/features/video_input/domain/quality_answers.dart';
import 'package:arty/features/video_input/domain/video_clip.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_metadata.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/features/video_input/domain/video_session.dart';
import 'package:arty/features/video_input/domain/video_validation.dart';

/// Version of the manifest JSON. Change it when a field is added, removed or changes meaning.
const int kVideoManifestSchemaVersion = 1;

/// How the brightness number was obtained, written next to it so it is never read as more than
/// it is: a mean over a few sampled frames, not a verdict on the footage.
const String kBrightnessMethod = 'sampled_frames_mean_luma_bt601';

enum ManifestStatus { ready, rejected }

/// What the user's main action produces. Three different things, never mixed up:
///  * [SessionIncomplete]: something is still missing; there is no manifest.
///  * [SessionReady]: every condition holds; the manifest says `ready`.
///  * [SessionRejected]: both clips exist and at least one failed validation; the manifest says
///    `rejected` and carries the reasons. It is a result, not a way forward: nothing may start
///    from it.
sealed class SessionAssessment {
  const SessionAssessment();
}

class SessionIncomplete extends SessionAssessment {
  const SessionIncomplete(this.blockers);
  final List<ReadinessBlocker> blockers;
}

class SessionReady extends SessionAssessment {
  const SessionReady(this.manifest);
  final VideoManifest manifest;
}

class SessionRejected extends SessionAssessment {
  const SessionRejected(this.manifest);
  final VideoManifest manifest;
}

/// Decides what [session] amounts to right now. Pure: the controller, the UI and the tests all
/// read the same answer.
///
///  * [checksRunning]: something is still being worked out, so nothing is `ready`. A brightness
///    measurement alone does not change the verdict on a pair that is already refused.
///  * [clipsChanging]: a picker is open or a file is being read, so the pair itself may be about
///    to change. No verdict of either kind.
///  * [unresolvedReplacements]: slots where a new video failed and the old one is still held,
///    waiting for "Try again" or "Keep current". No verdict of either kind: the user has not
///    said which videos the pair is.
SessionAssessment assessSession(
  VideoInputSession session,
  VideoInputLimits limits, {
  required DateTime now,
  bool checksRunning = false,
  bool clipsChanging = false,
  Set<VideoRole> unresolvedReplacements = const {},
}) {
  final blockers = session.readiness(
    limits,
    checksRunning: checksRunning || clipsChanging,
    unresolvedReplacements: unresolvedReplacements,
  );
  // Before any verdict, `rejected` included.
  if (clipsChanging || unresolvedReplacements.isNotEmpty) {
    return SessionIncomplete(blockers);
  }
  final personal = session.personal;
  final reference = session.reference;
  if (personal != null &&
      reference != null &&
      (!personal.validationUnder(limits).accepted ||
          !reference.validationUnder(limits).accepted)) {
    final manifest = VideoManifest.build(session, limits, now: now);
    if (manifest != null && manifest.status == ManifestStatus.rejected) {
      return SessionRejected(manifest);
    }
  }
  if (blockers.isNotEmpty) return SessionIncomplete(blockers);
  final manifest = VideoManifest.build(session, limits, now: now);
  if (manifest == null || manifest.status != ManifestStatus.ready) {
    return SessionIncomplete(blockers);
  }
  return SessionReady(manifest);
}

class ManifestFormatException implements Exception {
  const ManifestFormatException(this.message);

  final String message;

  @override
  String toString() => 'ManifestFormatException: $message';
}

/// The serialisable half of a [VideoClip]. It carries no path, file name, URI, thumbnail or media.
class ManifestClip {
  const ManifestClip({
    required this.clipId,
    required this.role,
    required this.rightsAcknowledgedAt,
    required this.metadata,
    required this.rejections,
    required this.answers,
    required this.flags,
    this.measuredMeanLuma,
  });

  /// Describes [clip] as judged by [limits]. A brightness value is written only when the user
  /// allowed analysis ([consented]), confirmed the rights to this clip and the clip can be used
  /// at all.
  factory ManifestClip.fromClip(
    VideoClip clip,
    VideoInputLimits limits, {
    required bool consented,
  }) {
    final rejections = clip.validationUnder(limits).rejections;
    final luma =
        consented && rejections.isEmpty && clip.rightsAcknowledgedAt != null
        ? clip.measuredMeanLuma
        : null;
    return ManifestClip(
      clipId: clip.id,
      role: clip.role,
      rightsAcknowledgedAt: clip.rightsAcknowledgedAt,
      metadata: clip.metadata,
      rejections: rejections,
      answers: clip.answers,
      flags: clipQualityFlags(
        clip.metadata,
        limits,
        answers: clip.answers,
        measuredMeanLuma: luma,
      ),
      measuredMeanLuma: luma,
    );
  }

  final String clipId;
  final VideoRole role;
  final DateTime? rightsAcknowledgedAt;
  final VideoMetadata metadata;
  final List<RejectionReason> rejections;
  final QualityAnswers answers;
  final List<QualityFlag> flags;
  final double? measuredMeanLuma;

  bool get accepted => rejections.isEmpty;

  Map<String, Object?> toJson() => {
    'clip_id': clipId,
    'role': _snake(role.name),
    'rights_acknowledged_at': rightsAcknowledgedAt == null
        ? null
        : _utc(rightsAcknowledgedAt!),
    'metadata': {
      'size_bytes': metadata.sizeBytes,
      'duration_ms': metadata.durationMs,
      'container': metadata.container,
      'video_codec': metadata.videoCodec,
      'width': metadata.width,
      'height': metadata.height,
      'rotation_degrees': metadata.rotationDegrees,
      'display_width': metadata.displayWidth,
      'display_height': metadata.displayHeight,
      'frame_rate_fps': metadata.frameRate,
      'bit_depth': metadata.bitDepth,
      'has_video_track': metadata.hasVideoTrack,
      'has_audio_track': metadata.hasAudioTrack,
      'decode_support': _snake(metadata.decodeSupport.name),
      'metadata_source': _snake(metadata.source.name),
    },
    'validation': {
      'status': accepted ? 'accepted' : 'rejected',
      'rejection_reasons': [for (final r in rejections) _snake(r.name)],
    },
    'measured_brightness': measuredMeanLuma == null
        ? null
        : {'mean_luma': measuredMeanLuma, 'method': kBrightnessMethod},
    'user_answers': {
      'single_person': answers.singlePerson?.name,
      'full_body': answers.fullBody?.name,
      'lighting': answers.lighting?.name,
    },
    'quality_flags': [for (final f in flags) _flagJson(f)],
  };

  static ManifestClip fromJson(Map<String, Object?> json, VideoRole expected) {
    final role = _enumOf(VideoRole.values, _str(json, 'role'), 'role');
    if (role != expected) {
      throw ManifestFormatException('role $role found where $expected belongs');
    }
    final meta = _obj(json, 'metadata');
    final validation = _obj(json, 'validation');
    final status = _str(validation, 'status');
    final reasons = [
      for (final r in _list(validation, 'rejection_reasons'))
        _enumOf(
          RejectionReason.values,
          _asStr(r, 'rejection_reasons'),
          'rejection reason',
        ),
    ];
    if ((status == 'accepted') != reasons.isEmpty ||
        (status != 'accepted' && status != 'rejected')) {
      throw const ManifestFormatException(
        'validation status contradicts its reasons',
      );
    }
    final brightness = json['measured_brightness'];
    double? meanLuma;
    if (brightness != null) {
      final measured = _asObj(brightness, 'measured_brightness');
      meanLuma = _numOrNull(measured, 'mean_luma');
      if (meanLuma == null || _str(measured, 'method') != kBrightnessMethod) {
        throw const ManifestFormatException(
          'measured_brightness needs a value and a known method',
        );
      }
    }
    final answers = _obj(json, 'user_answers');
    final clip = ManifestClip(
      clipId: _str(json, 'clip_id'),
      role: role,
      rightsAcknowledgedAt: _timeOrNull(json, 'rights_acknowledged_at'),
      metadata: VideoMetadata(
        sizeBytes: _int(meta, 'size_bytes'),
        durationMs: _intOrNull(meta, 'duration_ms'),
        container: _strOrNull(meta, 'container'),
        videoCodec: _strOrNull(meta, 'video_codec'),
        width: _intOrNull(meta, 'width'),
        height: _intOrNull(meta, 'height'),
        rotationDegrees: _intOrNull(meta, 'rotation_degrees'),
        frameRate: _numOrNull(meta, 'frame_rate_fps'),
        bitDepth: _intOrNull(meta, 'bit_depth'),
        hasVideoTrack: _bool(meta, 'has_video_track'),
        hasAudioTrack: _boolOrNull(meta, 'has_audio_track'),
        decodeSupport: _enumOf(
          DecodeSupport.values,
          _str(meta, 'decode_support'),
          'decode support',
        ),
        source: _enumOf(
          MetadataSource.values,
          _str(meta, 'metadata_source'),
          'metadata source',
        ),
      ),
      rejections: reasons,
      answers: QualityAnswers(
        singlePerson: _answerOrNull(answers, 'single_person'),
        fullBody: _answerOrNull(answers, 'full_body'),
        lighting: _answerOrNull(answers, 'lighting'),
      ),
      flags: [
        for (final f in _list(json, 'quality_flags'))
          _flagFrom(_asObj(f, 'quality_flags')),
      ],
      measuredMeanLuma: meanLuma,
    );
    // The displayed size is derived; a file that states another one contradicts itself.
    if (_intOrNull(meta, 'display_width') != clip.metadata.displayWidth ||
        _intOrNull(meta, 'display_height') != clip.metadata.displayHeight) {
      throw const ManifestFormatException(
        'display size does not match size and rotation',
      );
    }
    return clip;
  }
}

/// Output of S002 and input of S003: both clips described, with consent and quality statements.
///
/// It describes the clips; it does not carry them. S003 finds the file of a `clipId` through the
/// runtime clip resolver during the same session.
class VideoManifest {
  const VideoManifest({
    required this.sessionId,
    required this.createdAt,
    required this.status,
    required this.skill,
    required this.dominantFoot,
    required this.processingConsentAt,
    required this.personal,
    required this.reference,
    required this.sessionFlags,
  });

  /// Builds the manifest of a finished session, or `null` while the user is still working.
  ///
  /// `ready` needs every condition of [VideoInputSession.readiness]. `rejected` is returned when
  /// both clips exist and one of them fails [limits], so the next step can see why. Anything
  /// else (a missing answer, no consent yet, a recovered pick whose role is not known) is not a
  /// manifest. The result always passes [fromJson] with the same [limits]; a session that
  /// cannot be written that way gives `null`.
  static VideoManifest? build(
    VideoInputSession session,
    VideoInputLimits limits, {
    required DateTime now,
  }) {
    final personal = session.personal;
    final reference = session.reference;
    if (personal == null || reference == null) return null;
    if (personal.roleUnconfirmed || reference.roleUnconfirmed) return null;
    final anyRejected =
        !personal.validationUnder(limits).accepted ||
        !reference.validationUnder(limits).accepted;
    if (!anyRejected && !session.isReady(limits)) return null;
    final consent = session.processingConsentAt;
    final foot = session.dominantFoot;
    if (!anyRejected && (consent == null || foot == null)) return null;
    final manifest = VideoManifest(
      sessionId: session.sessionId,
      createdAt: now.toUtc(),
      status: anyRejected ? ManifestStatus.rejected : ManifestStatus.ready,
      skill: session.skill,
      dominantFoot: foot,
      processingConsentAt: consent,
      personal: ManifestClip.fromClip(
        personal,
        limits,
        consented: consent != null,
      ),
      reference: ManifestClip.fromClip(
        reference,
        limits,
        consented: consent != null,
      ),
      sessionFlags: session.sessionFlags(),
    );
    try {
      manifest._checkConsistency(limits);
    } on ManifestFormatException {
      return null;
    }
    return manifest;
  }

  final String sessionId;
  final DateTime createdAt;
  final ManifestStatus status;
  final String skill;
  final DominantFoot? dominantFoot;
  final DateTime? processingConsentAt;
  final ManifestClip personal;
  final ManifestClip reference;
  final List<QualityFlag> sessionFlags;

  Map<String, Object?> toJson() => {
    'schema_version': kVideoManifestSchemaVersion,
    'session_id': sessionId,
    'created_at': _utc(createdAt),
    'status': _snake(status.name),
    'skill': skill,
    'dominant_foot': dominantFoot?.name,
    'processing_consent': {
      'granted_at': processingConsentAt == null
          ? null
          : _utc(processingConsentAt!),
      'scope': 'on_device_analysis',
      'cloud_processing': false,
    },
    'personal_video': personal.toJson(),
    'reference_video': reference.toJson(),
    'session_quality_flags': [for (final f in sessionFlags) _flagJson(f)],
  };

  /// Reads a manifest and refuses one that contradicts itself. [limits] are the ones the clips
  /// are judged by: a clip written down as accepted must still be accepted by them, so a hand
  /// edited or damaged file can never be taken for `ready`.
  static VideoManifest fromJson(
    Map<String, Object?> json, {
    VideoInputLimits limits = VideoInputLimits.defaults,
  }) {
    final version = json['schema_version'];
    if (version != kVideoManifestSchemaVersion) {
      throw const ManifestFormatException('unsupported schema_version');
    }
    final consent = _obj(json, 'processing_consent');
    final status = _enumOf(
      ManifestStatus.values,
      _str(json, 'status'),
      'status',
    );
    final footName = _strOrNull(json, 'dominant_foot');
    if (!json.containsKey('dominant_foot')) {
      throw const ManifestFormatException('missing dominant_foot');
    }
    final foot = footName == null
        ? null
        : _enumOf(DominantFoot.values, footName, 'dominant_foot');
    final consentAt = _timeOrNull(consent, 'granted_at');
    if (status == ManifestStatus.ready && (foot == null || consentAt == null)) {
      throw const ManifestFormatException(
        'a ready manifest needs a dominant foot and a processing consent',
      );
    }
    if (_str(consent, 'scope') != 'on_device_analysis' ||
        _bool(consent, 'cloud_processing')) {
      throw const ManifestFormatException(
        'processing consent must be on-device only in schema v1',
      );
    }
    final manifest = VideoManifest(
      sessionId: _str(json, 'session_id'),
      createdAt: _time(json, 'created_at'),
      status: status,
      skill: _str(json, 'skill'),
      dominantFoot: foot,
      processingConsentAt: consentAt,
      personal: ManifestClip.fromJson(
        _obj(json, 'personal_video'),
        VideoRole.personal,
      ),
      reference: ManifestClip.fromJson(
        _obj(json, 'reference_video'),
        VideoRole.reference,
      ),
      sessionFlags: [
        for (final f in _list(json, 'session_quality_flags'))
          _flagFrom(_asObj(f, 'session_quality_flags')),
      ],
    );
    manifest._checkConsistency(limits);
    return manifest;
  }

  /// The one domain check, used when a manifest is built and when it is read.
  void _checkConsistency(VideoInputLimits limits) {
    if (skill != kSkillShootingBasic) {
      // The value is not echoed: an edited file could put anything there.
      throw const ManifestFormatException('unsupported skill');
    }
    if (personal.role != VideoRole.personal ||
        reference.role != VideoRole.reference) {
      throw const ManifestFormatException('a clip is in the wrong role');
    }
    for (final id in [sessionId, personal.clipId, reference.clipId]) {
      if (!_opaqueId.hasMatch(id)) {
        throw const ManifestFormatException('an id is empty or not opaque');
      }
    }
    if (personal.clipId == reference.clipId) {
      throw const ManifestFormatException('both clips have the same clip_id');
    }
    _checkSessionFlags();
    for (final clip in [personal, reference]) {
      // Refused for both statuses: a rejected manifest must not carry nonsense either.
      if (clip.metadata.hasImpossibleValues) {
        throw const ManifestFormatException(
          'a clip has metadata that cannot exist',
        );
      }
      _checkMeasurementAndFlags(clip, limits);
      // The written reasons must be exactly the set the metadata gives under [limits]: none
      // missing, none extra, none repeated. Order carries no meaning. Comparing only the length
      // and "every written reason is a valid one" let `[a, a]` stand in for `[a, b]`.
      final judged = validateVideo(clip.metadata, limits).rejections.toSet();
      final written = clip.rejections;
      final writtenSet = written.toSet();
      if (writtenSet.length != written.length ||
          writtenSet.length != judged.length ||
          !judged.containsAll(writtenSet)) {
        throw const ManifestFormatException(
          'a clip\'s rejection reasons do not match its metadata',
        );
      }
    }
    final anyRejected = !personal.accepted || !reference.accepted;
    switch (status) {
      case ManifestStatus.rejected:
        if (!anyRejected) {
          throw const ManifestFormatException(
            'a rejected manifest needs a rejected clip',
          );
        }
      case ManifestStatus.ready:
        if (anyRejected) {
          throw const ManifestFormatException(
            'a ready manifest cannot contain a rejected clip',
          );
        }
        for (final clip in [personal, reference]) {
          final a = clip.answers;
          if (clip.rightsAcknowledgedAt == null) {
            throw const ManifestFormatException(
              'a ready manifest needs the rights acknowledgement of both clips',
            );
          }
          if (a.singlePerson != Answer.yes || a.fullBody != Answer.yes) {
            throw const ManifestFormatException(
              'a ready manifest needs both clips confirmed as one person, full body',
            );
          }
          if (!a.complete) {
            throw const ManifestFormatException(
              'a ready manifest needs every quality question answered',
            );
          }
        }
    }
  }

  /// v1 does not store the camera angle answer itself, only the flag it produced. So the reader
  /// can check the shape of the flag but not that the user really gave that answer.
  void _checkSessionFlags() {
    const angle = {
      QualityFlagCode.angleMismatchReported,
      QualityFlagCode.angleUnsureReported,
    };
    if (sessionFlags.length > 1 ||
        sessionFlags.any(
          (f) =>
              !angle.contains(f.code) ||
              f.severity != FlagSeverity.warning ||
              f.source != FlagSource.userReported,
        )) {
      throw const ManifestFormatException('invalid session quality flags');
    }
  }

  /// A brightness number exists only for a usable clip analysed with consent and with the
  /// rights to it confirmed (ADR-025), and the written flags are exactly the ones the facts
  /// give: none missing, extra, repeated or relabelled.
  void _checkMeasurementAndFlags(ManifestClip clip, VideoInputLimits limits) {
    final luma = clip.measuredMeanLuma;
    if (luma != null) {
      if (!luma.isFinite || luma < 0 || luma > 1) {
        throw const ManifestFormatException('brightness is out of range');
      }
      if (processingConsentAt == null ||
          clip.rightsAcknowledgedAt == null ||
          !clip.accepted) {
        throw const ManifestFormatException(
          'brightness without consent or rights, or for a rejected clip',
        );
      }
    }
    final derived = clipQualityFlags(
      clip.metadata,
      limits,
      answers: clip.answers,
      measuredMeanLuma: luma,
    ).toSet();
    if (clip.flags.length != derived.length ||
        !derived.containsAll(clip.flags) ||
        clip.flags.toSet().length != clip.flags.length) {
      throw const ManifestFormatException(
        'a clip\'s quality flags do not match its facts',
      );
    }
  }
}

// ---- helpers: strict reading, no coercion ----

/// Ids are random and opaque: nothing that could be a file name or a path.
final _opaqueId = RegExp(r'^[A-Za-z0-9-]{1,64}$');

String _snake(String camel) =>
    camel.replaceAllMapped(RegExp('[A-Z]'), (m) => '_${m[0]!.toLowerCase()}');

String _utc(DateTime t) => t.toUtc().toIso8601String();

Map<String, Object?> _flagJson(QualityFlag f) => {
  'code': _snake(f.code.name),
  'severity': f.severity.name,
  'source': _snake(f.source.name),
};

QualityFlag _flagFrom(Map<String, Object?> json) => QualityFlag(
  _enumOf(QualityFlagCode.values, _str(json, 'code'), 'flag code'),
  _enumOf(FlagSeverity.values, _str(json, 'severity'), 'flag severity'),
  _enumOf(FlagSource.values, _str(json, 'source'), 'flag source'),
);

T _enumOf<T extends Enum>(List<T> values, String text, String what) {
  for (final v in values) {
    if (_snake(v.name) == text) return v;
  }
  throw ManifestFormatException('unknown $what');
}

Map<String, Object?> _asObj(Object? v, String key) {
  if (v is Map) return Map<String, Object?>.from(v);
  throw ManifestFormatException('$key must be an object');
}

Map<String, Object?> _obj(Map<String, Object?> json, String key) {
  if (!json.containsKey(key)) throw ManifestFormatException('missing $key');
  return _asObj(json[key], key);
}

List<Object?> _list(Map<String, Object?> json, String key) {
  final v = json[key];
  if (v is List) return v;
  throw ManifestFormatException('$key must be a list');
}

String _asStr(Object? v, String key) {
  if (v is String) return v;
  throw ManifestFormatException('$key must be a string');
}

String _str(Map<String, Object?> json, String key) {
  if (!json.containsKey(key)) throw ManifestFormatException('missing $key');
  return _asStr(json[key], key);
}

String? _strOrNull(Map<String, Object?> json, String key) {
  final v = json[key];
  return v == null ? null : _asStr(v, key);
}

int _int(Map<String, Object?> json, String key) {
  if (!json.containsKey(key)) throw ManifestFormatException('missing $key');
  final v = json[key];
  if (v is int) return v;
  throw ManifestFormatException('$key must be an integer');
}

int? _intOrNull(Map<String, Object?> json, String key) {
  final v = json[key];
  if (v == null) return null;
  if (v is int) return v;
  throw ManifestFormatException('$key must be an integer');
}

double? _numOrNull(Map<String, Object?> json, String key) {
  final v = json[key];
  if (v == null) return null;
  if (v is num) return v.toDouble();
  throw ManifestFormatException('$key must be a number');
}

bool _bool(Map<String, Object?> json, String key) {
  final v = json[key];
  if (v is bool) return v;
  throw ManifestFormatException('$key must be a boolean');
}

bool? _boolOrNull(Map<String, Object?> json, String key) {
  final v = json[key];
  if (v == null) return null;
  if (v is bool) return v;
  throw ManifestFormatException('$key must be a boolean');
}

/// `YYYY-MM-DDTHH:MM:SS`, an optional fraction of 1 to 6 digits and `Z`: the only form that is
/// written. Each number is then range checked, because `DateTime` would silently roll an
/// impossible date (31 February, hour 25) over into another one.
final _utcTime = RegExp(
  r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?Z$',
);

DateTime _time(Map<String, Object?> json, String key) {
  // Only UTC is written, so only UTC is read: an offset would silently shift the instant.
  final match = _utcTime.firstMatch(_str(json, key));
  if (match == null) {
    throw ManifestFormatException('$key must be a UTC time ending in Z');
  }
  final [year, month, day, hour, minute, second] = [
    for (var i = 1; i <= 6; i++) int.parse(match[i]!),
  ];
  // Day 0 of the next month is the last day of this one (leap years included).
  final lastDay = month >= 1 && month <= 12
      ? DateTime.utc(year, month + 1, 0).day
      : 0;
  if (day < 1 || day > lastDay || hour > 23 || minute > 59 || second > 59) {
    throw ManifestFormatException('$key is not a valid time');
  }
  final micros = int.parse((match[7] ?? '').padRight(6, '0'));
  return DateTime.utc(
    year,
    month,
    day,
    hour,
    minute,
    second,
    micros ~/ 1000,
    micros % 1000,
  );
}

DateTime? _timeOrNull(Map<String, Object?> json, String key) =>
    json[key] == null ? null : _time(json, key);

Answer? _answerOrNull(Map<String, Object?> json, String key) {
  final v = json[key];
  return v == null ? null : _enumOf(Answer.values, _asStr(v, key), key);
}
