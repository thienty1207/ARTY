/// SPEC-003 / ADR-033: where the time and the memory of the trial go on Android. It times the app's
/// own session, following and analysis code; the only screen is the measuring screen, for the
/// frames of the UI. Nothing is judged on time: the numbers are reported.
///
/// Profile APK with `-Party.poseTrial=true` and `--dart-define=ARTY_POSE_TRIAL=true`, run by
/// `tests/e2e/pose_trial_android.py benchmark`. No picture is taken: some clips show real people.
library;

import 'dart:async';
import 'dart:developer';
import 'dart:io';
import 'dart:isolate';
import 'dart:ui' as ui;

import 'package:arty/core/pose_trial.dart';
import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/motion/application/motion_isolate.dart';
import 'package:arty/features/motion/application/follow_clip.dart';
import 'package:arty/features/motion/domain/pose_sequence.dart';
import 'package:arty/features/motion/domain/selection/regions.dart';
import 'package:arty/features/person_selection/data/following.dart';
import 'package:arty/features/person_selection/data/pose_session.dart';
import 'package:arty/features/person_selection/data/session_clip_measurer.dart';
import 'package:arty/features/person_selection/data/session_frame_reader.dart';
import 'package:arty/features/person_selection/domain/analysis_trial.dart';
import 'package:arty/features/person_selection/domain/clip_measurement.dart';
import 'package:arty/features/person_selection/presentation/measuring_screen.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/platform/pose_session_api.g.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/scheduler.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support/pose_trial_support.dart';

/// method, start and duration in microseconds, bytes sent, bytes received.
typedef _Call = (String, int, int, int, int);

/// Times every message of the bridge and counts its bytes.
class _TimingMessenger extends BinaryMessenger {
  const _TimingMessenger(this.inner, this.record);

  final BinaryMessenger inner;
  final void Function(_Call) record;

  @override
  Future<ByteData?> send(String channel, ByteData? message) async {
    final method = channel.split('.').last;
    final sent = message?.lengthInBytes ?? 0;
    final start = Timeline.now;
    final reply = await inner.send(channel, message);
    record((
      method,
      start,
      Timeline.now - start,
      sent,
      reply?.lengthInBytes ?? 0,
    ));
    return reply;
  }

  @override
  void setMessageHandler(String channel, MessageHandler? handler) =>
      inner.setMessageHandler(channel, handler);

  @override
  Future<void> handlePlatformMessage(
    String channel,
    ByteData? data,
    ui.PlatformMessageResponseCallback? callback,
  ) => throw UnsupportedError('nothing comes from the platform on this bridge');
}

/// Top level, so that the closure carries nothing but the port into the worker.
PoseApiConnector _timedConnector(SendPort sink) => (token) {
  BackgroundIsolateBinaryMessenger.ensureInitialized(token!);
  return PoseSessionHostApi(
    binaryMessenger: _TimingMessenger(
      BackgroundIsolateBinaryMessenger.instance,
      sink.send,
    ),
  );
};

/// The smallest calls of the bridge. `cancel` is answered at once on the platform thread; `close`
/// also goes through the worker thread and back, as every call of a frame does.
Future<Map<String, List<int>>> _roundTrips() async {
  final api = PoseSessionHostApi();
  final times = {'cancel': <int>[], 'close': <int>[]};
  for (var i = 0; i < 220; i++) {
    for (final (name, call) in [('cancel', api.cancel), ('close', api.close)]) {
      final start = Timeline.now;
      await call('bench-none');
      // The first calls warm up the channel.
      if (i >= 20) times[name]!.add(Timeline.now - start);
    }
  }
  return times;
}

Future<Map<String, List<int>>> _roundTripsInBackground(
  RootIsolateToken token,
) => Isolate.run(() async {
  BackgroundIsolateBinaryMessenger.ensureInitialized(token);
  return _roundTrips();
});

/// Nearest rank percentiles, in microseconds.
Map<String, Object?> _stats(List<int> values) {
  if (values.isEmpty) return {'n': 0};
  final sorted = [...values]..sort();
  int at(double share) =>
      sorted[(share * sorted.length).ceil().clamp(1, sorted.length) - 1];
  return {
    'n': sorted.length,
    'median': at(0.5),
    'p95': at(0.95),
    'max': sorted.last,
    'mean': sorted.reduce((a, b) => a + b) ~/ sorted.length,
  };
}

/// User and system time of the process so far, in clock ticks (/proc/self/stat fields 14, 15).
int _cpuTicks() {
  final stat = File('/proc/self/stat').readAsStringSync();
  final fields = stat.substring(stat.lastIndexOf(')') + 2).split(' ');
  return int.parse(fields[11]) + int.parse(fields[12]);
}

class _Bench {
  _Bench(BinaryMessenger platform) {
    api = CountingBenchApi(_TimingMessenger(platform, calls.add));
    sessions = PoseSessions(api);
    inbox.listen((message) => calls.add(message as _Call));
  }

  final calls = <_Call>[];
  final inbox = ReceivePort();
  late final CountingBenchApi api;
  late final PoseSessions sessions;

  FollowingRunner runner(String way) => way == 'caller_isolate'
      ? FollowingHere(api)
      : FollowingInIsolate(connect: _timedConnector(inbox.sendPort));
}

class CountingBenchApi extends PoseSessionHostApi {
  CountingBenchApi(BinaryMessenger messenger)
    : super(binaryMessenger: messenger);

  final opened = <String>[];

  @override
  Future<OpenedClip> open(String sessionId, String path) {
    opened.add(sessionId);
    return super.open(sessionId, path);
  }
}

/// The largest person as the app hands him on: the middle of his box, and the box.
typedef _Chosen = ({PointChoice point, BoxChoice box});

const _ways = ['caller_isolate', 'background_isolate'];

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  late TrialInput input;
  setUpAll(() async => input = await TrialInput.load());

  testWidgets(
    'time and memory of the trial',
    timeout: const Timeout(Duration(hours: 6)),
    (tester) async {
      expect(isPoseTrial, isTrue, reason: 'APK built without the trial');
      expect(
        kProfileMode,
        isTrue,
        reason: 'times of a debug build say nothing',
      );
      final platform = tester.binding.defaultBinaryMessenger.delegate;
      final clips = (input.config['order'] as List).cast<String>();
      final variants = (input.config['variants'] as List).cast<String>();
      final ticks = input.config['clock_ticks_per_second'] as int;
      final runs = <Map<String, Object?>>[];
      final cancels = <Map<String, Object?>>[];
      final failures = <String>[];
      final report = <String, Object?>{
        'test': 'benchmark',
        'build_mode': 'profile',
        'device': input.config['device'],
        'app_commit': const String.fromEnvironment('ARTY_COMMIT'),
        'subset': input.config['subset'],
        'units': 'times in microseconds (_us), memory in bytes',
        'method':
            'the app session, following and analysis code; each message of the '
            'bridge timed where it is sent; RSS sampled every 100 ms; CPU time '
            'from /proc/self/stat at $ticks ticks a second; nearest rank P95; '
            'answers_sha256 is the SHA-256 of the outcome and the whole '
            'followed clip with its coordinates as kept, to five decimals',
        'runs': runs,
        'cancels': cancels,
        'failures': failures,
        'complete': false,
      };

      final token = RootIsolateToken.instance!;
      final trips = {
        _ways[0]: await _roundTrips(),
        _ways[1]: await _roundTripsInBackground(token),
      };
      report['round_trip_us'] = {
        for (final way in _ways)
          way: {
            for (final MapEntry(:key, :value) in trips[way]!.entries)
              key: _stats(value),
          },
      };

      /// The reader of the choose step, then the measuring, then the analysis: one run.
      Future<(Map<String, Object?>, _Chosen?, ClipOutcome?)> once(
        _Bench bench,
        String clip,
        String variant,
        String way,
        String order,
      ) async {
        final path = input.clip(clip).path;
        final facts = input.framesOf(clip);
        final row = <String, Object?>{
          'clip': clip,
          'variant': variant,
          'way': way,
          'order': order,
          'frames_of_file': facts,
        };
        final rssBefore = ProcessInfo.currentRss;
        var rssPeak = rssBefore;
        final sampler = Timer.periodic(const Duration(milliseconds: 100), (_) {
          final now = ProcessInfo.currentRss;
          if (now > rssPeak) rssPeak = now;
        });
        final cpu = _cpuTicks();
        final clock = Stopwatch()..start();
        _Chosen? choice;
        try {
          final reader = SessionFrameReader(
            bench.sessions,
            path,
            variant: variant,
          );
          final timeline = await reader.open();
          row['open_us'] = clock.elapsedMicroseconds;
          for (final share in [0.0, 0.1, 0.25, 0.5, 0.75]) {
            final index = (share * (timeline.length - 1)).round();
            final shown = await reader.frameAt(index);
            if (shown.people.isEmpty) continue;
            row['first_people_us'] = clock.elapsedMicroseconds;
            row['first_people_frame'] = index;
            row['people_on_it'] = shown.people.length;
            // The largest one: a rule, so that both variants and ways follow alike.
            final box = shown.people.reduce(
              (a, b) =>
                  (a.right - a.left) * (a.bottom - a.top) >=
                      (b.right - b.left) * (b.bottom - b.top)
                  ? a
                  : b,
            );
            final at = shown.moment.timeMs;
            choice = (
              point: PointChoice(
                at,
                x: (box.left + box.right) / 2,
                y: (box.top + box.bottom) / 2,
              ),
              box: BoxChoice(
                at,
                left: box.left,
                top: box.top,
                right: box.right,
                bottom: box.bottom,
              ),
            );
            break;
          }
          await reader.close();
          final readerUs = clock.elapsedMicroseconds;
          if (choice == null) {
            row['ended'] = 'nobody_on_the_sampled_frames';
            return (row, null, null);
          }

          final started = Timeline.now;
          var done = 0;
          final job = SessionClipMeasurer(bench.sessions, bench.runner(way))
              .measure(
                MeasureRequest(
                  path: path,
                  clipId: 'bench-${runs.length}',
                  role: VideoRole.personal,
                  choices: [choice.point],
                  shown: [choice.box],
                  variant: variant,
                ),
                onProgress: (at, _) => done = at,
              );
          final outcome = await job.outcome;
          final measureUs = Timeline.now - started;
          row['measure_us'] = measureUs;
          row['frames_followed'] = done;
          row['ended'] = switch (outcome) {
            ClipComplete() => 'complete',
            ClipLost() => 'lost',
            ClipNobody() => 'nobody',
            ClipFailed(:final failure) => 'failed_${failure.code}',
            ClipCancelled() => 'cancelled',
          };
          if (outcome is ClipFailed || outcome is ClipCancelled) {
            failures.add('$clip $variant $way: ended ${row['ended']}');
          }
          if (outcome is ClipComplete && done != facts) {
            failures.add('$clip $variant $way: $done frames, file has $facts');
          }
          final FollowedClip? followed = switch (outcome) {
            ClipComplete(:final followed) => followed,
            ClipLost(:final kept) => kept,
            ClipNobody(:final kept) => kept,
            _ => null,
          };
          row['frames_with_person'] = followed?.sequence.frames
              .where((f) => f.status == FrameStatus.pose)
              .length;

          var analyseUs = 0;
          if (followed != null) {
            final analysing = Stopwatch()..start();
            final analysis = await startMotionAnalysis([
              ClipRequest(followed.sequence),
            ], reliableOnly: true);
            await analysis.result;
            analyseUs = analysing.elapsedMicroseconds;
            row['analyse_us'] = analyseUs;
          } else {
            row['analyse_us'] = null;
          }
          row['whole_us'] = readerUs + measureUs + analyseUs;

          // The worker's last records may arrive just after its outcome.
          await Future<void>.delayed(const Duration(milliseconds: 500));
          // By its start: a call of a job cancelled before may still be answering.
          final calls = bench.calls.where((c) => c.$2 >= started).toList()
            ..sort((a, b) => a.$2.compareTo(b.$2));
          // A choice that is asked again starts the clip anew: the last start is the measured one.
          final starts = calls.where((c) => c.$1 == 'startFollowing').toList();
          final nexts = calls
              .where((c) => c.$1 == 'next' && c.$2 >= starts.last.$2)
              .toList();
          row['starts'] = starts.length;
          row['frames_decoded'] = nexts.length;
          if (outcome is ClipComplete && nexts.length != done + 1) {
            failures.add(
              '$clip $variant $way $order: ${nexts.length} next calls '
              'for $done frames',
            );
          }
          row['measure_open_us'] = calls
              .where((c) => c.$1 == 'open')
              .firstOrNull
              ?.$3;
          row['start_following_us'] = calls
              .where((c) => c.$1 == 'startFollowing')
              .firstOrNull
              ?.$3;
          final whole = <int>[], waitNext = <int>[], waitLook = <int>[];
          final waitColours = <int>[], rest = <int>[];
          final sent = <int>[], received = <int>[], count = <int>[];
          for (var i = 0; i + 1 < nexts.length; i++) {
            final inFrame = calls.where(
              (c) =>
                  const ['next', 'look', 'colours'].contains(c.$1) &&
                  c.$2 >= nexts[i].$2 &&
                  c.$2 < nexts[i + 1].$2,
            );
            int sum(int Function(_Call) of, [String? method]) => inFrame
                .where((c) => method == null || c.$1 == method)
                .fold(0, (total, c) => total + of(c));
            whole.add(nexts[i + 1].$2 - nexts[i].$2);
            waitNext.add(sum((c) => c.$3, 'next'));
            waitLook.add(sum((c) => c.$3, 'look'));
            waitColours.add(sum((c) => c.$3, 'colours'));
            rest.add(whole.last - sum((c) => c.$3));
            sent.add(sum((c) => c.$4));
            received.add(sum((c) => c.$5));
            count.add(inFrame.length);
          }
          row['per_frame_us'] = {
            'whole': _stats(whole),
            'waiting_next': _stats(waitNext),
            'waiting_look': _stats(waitLook),
            'waiting_colours': _stats(waitColours),
            'dart_rest': _stats(rest),
          };
          row['per_frame_bytes_sent'] = _stats(sent);
          row['per_frame_bytes_received'] = _stats(received);
          final allFrames = whole.fold(0, (a, b) => a + b);
          final allCalls = count.fold(0, (a, b) => a + b);
          row['frames_us'] = allFrames;
          row['calls_per_frame'] = count.isEmpty
              ? null
              : allCalls / count.length;
          row['channel_share_estimate'] = allFrames == 0
              ? null
              : {
                  for (final MapEntry(:key, :value) in trips[way]!.entries)
                    'by_${key}_round_trip':
                        (_stats(value)['median']! as int) *
                        allCalls /
                        allFrames,
                };
          return (row, choice, outcome);
        } finally {
          sampler.cancel();
          row['cpu_ms'] = (_cpuTicks() - cpu) * 1000 ~/ ticks;
          row['wall_us'] = clock.elapsedMicroseconds;
          await Future<void>.delayed(const Duration(seconds: 1));
          row['rss_before'] = rssBefore;
          row['rss_peak'] = rssPeak;
          row['rss_after_close'] = ProcessInfo.currentRss;
          row['rss_process_lifetime_peak'] = ProcessInfo.maxRss;
        }
      }

      /// A run that breaks is a line of the report, and the others still run.
      Future<_Chosen?> record(
        _Bench bench,
        String clip,
        String variant,
        String way,
        String order,
      ) async {
        try {
          final (row, choice, outcome) = await once(
            bench,
            clip,
            variant,
            way,
            order,
          );
          // After everything that is measured.
          row['answers_sha256'] = outcome == null
              ? null
              : answersSha256(outcome);
          runs.add(row);
          input.write(report);
          // ignore: avoid_print
          print(
            'ARTY_BENCH $clip $variant $way $order: ${row['ended']} '
            '${row['measure_us']} us',
          );
          for (final id in bench.api.opened) {
            if (await nativeHolds(id)) {
              failures.add('$clip $variant $way: a session is left open');
            }
          }
          bench.api.opened.clear();
          return choice;
        } on Object catch (error) {
          // The type and code only: a text of the platform may hold a path.
          failures.add(
            '$clip $variant $way: ${error.runtimeType} '
            '${error is Exception ? readFailureOf(error).code : ''}',
          );
          input.write(report);
          return null;
        }
      }

      for (final variant in variants) {
        for (final way in _ways) {
          final bench = _Bench(platform);
          // One sessions object for all: every run but the first is one more in a row.
          for (final (i, clip) in clips.indexed) {
            await record(bench, clip, variant, way, i == 0 ? 'first' : 'next');
          }

          // Cancel after ten frames, then the same clip again.
          final clip = input.config['cancel_clip'] as String;
          final choice = await record(
            bench,
            clip,
            variant,
            way,
            'before_cancel',
          );
          if (choice != null) {
            final atTen = Completer<void>();
            final job = SessionClipMeasurer(bench.sessions, bench.runner(way))
                .measure(
                  MeasureRequest(
                    path: input.clip(clip).path,
                    clipId: 'bench-cancel',
                    role: VideoRole.personal,
                    choices: [choice.point],
                    shown: [choice.box],
                    variant: variant,
                  ),
                  onProgress: (done, _) {
                    if (done >= 10 && !atTen.isCompleted) atTen.complete();
                  },
                );
            await Future.any([atTen.future, job.outcome]);
            final reached = atTen.isCompleted;
            final cancelledAt = Timeline.now;
            job.cancel();
            final outcome = await job.outcome;
            Iterable<_Call> closes() => bench.calls.where(
              (c) => c.$1 == 'close' && c.$2 >= cancelledAt,
            );
            final end = DateTime.now().add(openLimit);
            while (closes().isEmpty && DateTime.now().isBefore(end)) {
              await Future<void>.delayed(const Duration(milliseconds: 5));
            }
            final closed = closes().firstOrNull;
            final held = await nativeHolds(bench.api.opened.last);
            bench.api.opened.clear();
            cancels.add({
              'clip': clip,
              'variant': variant,
              'way': way,
              'until_session_closed_us': closed == null
                  ? null
                  : closed.$2 + closed.$3 - cancelledAt,
              'native_still_holds_it': held,
            });
            if (!reached ||
                outcome is! ClipCancelled ||
                closed == null ||
                held) {
              failures.add('$clip $variant $way: cancel did not end cleanly');
            }
            await record(bench, clip, variant, way, 'after_cancel');
          } else {
            failures.add('$clip $variant $way: nobody to cancel on');
          }
          bench.inbox.close();
        }
      }

      // A frame when the progress changed, as in the app, then a frame at every vsync.
      for (final (name, everyFrame) in const [
        ('ui_of_the_app_while_measuring', false),
        ('ui_while_measuring_in_background', true),
      ]) {
        report[name] = await _uiFrames(
          tester,
          platform,
          input,
          everyFrame: everyFrame,
        );
      }
      report['complete'] = true;
      input.write(report);
      expect(failures, isEmpty);
    },
  );
}

/// The app's measuring screen with the app's way of measuring beneath it.
Future<Map<String, Object?>> _uiFrames(
  WidgetTester tester,
  BinaryMessenger platform,
  TrialInput input, {
  required bool everyFrame,
}) async {
  final clip = input.config['cancel_clip'] as String;
  final path = input.clip(clip).path;
  final sessions = PoseSessions(PoseSessionHostApi());
  final reader = SessionFrameReader(sessions, path);
  await reader.open();
  final shown = await reader.frameAt(0);
  await reader.close();
  if (shown.people.isEmpty) return {'not_run': 'nobody on the first frame'};
  final box = shown.people.first;

  final progress = ValueNotifier<(int, int)?>(null);
  await tester.pumpWidget(
    MaterialApp(
      theme: buildTheme(Brightness.light),
      home: Stack(
        children: [
          ValueListenableBuilder(
            valueListenable: progress,
            builder: (context, value, _) => MeasuringScreen(
              texts: texts,
              own: MeasuringClip(phase: TrialPhase.measuring, progress: value),
              onCancel: () {},
            ),
          ),
          // Keeps a frame coming at every vsync, so that a blocked UI thread shows.
          if (everyFrame)
            const Align(
              alignment: Alignment.bottomRight,
              child: CircularProgressIndicator(),
            ),
        ],
      ),
    ),
  );
  final binding = tester.binding as LiveTestWidgetsFlutterBinding;
  final policy = binding.framePolicy;
  // The test binding asks for a frame at every vsync, which the app does not: there one is drawn when
  // the progress changed. Under this policy only the engine is asked, below.
  binding.framePolicy = everyFrame
      ? LiveTestWidgetsFlutterBindingFramePolicy.fullyLive
      : LiveTestWidgetsFlutterBindingFramePolicy.benchmark;
  final timings = <FrameTiming>[];
  void take(List<FrameTiming> more) => timings.addAll(more);
  await Future<void>.delayed(const Duration(seconds: 2));
  SchedulerBinding.instance.addTimingsCallback(take);
  var last = Timeline.now;
  var longestGap = 0;
  final ticker = Timer.periodic(const Duration(milliseconds: 16), (_) {
    final now = Timeline.now;
    if (now - last > longestGap) longestGap = now - last;
    last = now;
  });
  final from = Timeline.now;
  final outcome = await SessionClipMeasurer(sessions, FollowingInIsolate())
      .measure(
        MeasureRequest(
          path: path,
          clipId: 'bench-ui',
          role: VideoRole.personal,
          choices: [
            PointChoice(
              shown.moment.timeMs,
              x: (box.left + box.right) / 2,
              y: (box.top + box.bottom) / 2,
            ),
          ],
        ),
        onProgress: (done, total) {
          progress.value = (done, total);
          if (!everyFrame) binding.platformDispatcher.scheduleFrame();
        },
      )
      .outcome;
  final took = Timeline.now - from;
  ticker.cancel();
  // Timings are handed over in batches, about once a second.
  await Future<void>.delayed(const Duration(seconds: 2));
  SchedulerBinding.instance.removeTimingsCallback(take);
  binding.framePolicy = policy;
  int longest(Duration Function(FrameTiming) of) => timings.fold(
    0,
    (max, t) => of(t).inMicroseconds > max ? of(t).inMicroseconds : max,
  );
  return {
    'clip': clip,
    'variant': kTrialPoseVariant,
    'ended': outcome.runtimeType.toString(),
    'measure_us': took,
    'frames_drawn': timings.length,
    'longest_build_us': longest((t) => t.buildDuration),
    'longest_raster_us': longest((t) => t.rasterDuration),
    'longest_frame_total_us': longest((t) => t.totalSpan),
    'longest_gap_of_a_16ms_timer_on_the_ui_isolate_us': longestGap,
  };
}
