import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/features/shell/sample_text.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class TrainingSession {
  const TrainingSession({
    required this.title,
    required this.focus,
    required this.drillsDone,
    required this.drillsTotal,
    required this.minutes,
  });

  final SampleText title;
  final SampleText focus;
  final int drillsDone;
  final int drillsTotal;
  final int minutes;
}

class Drill {
  const Drill(this.title, this.minutes, this.image, {this.done = false});

  final SampleText title;
  final int minutes;
  final String image;
  final bool done;
}

class PastSession {
  const PastSession(this.title, this.daysAgo);

  final SampleText title;
  final int daysAgo;
}

class TrainingData {
  const TrainingData({
    this.current,
    this.drills = const [],
    this.history = const [],
  });

  final TrainingSession? current;
  final List<Drill> drills;
  final List<PastSession> history;

  bool get isEmpty => current == null && drills.isEmpty && history.isEmpty;
}

// There is no training engine yet (SPEC-027/028). A production installation is always empty;
// a debug build shows a sample to review the layout.
final trainingProvider = Provider<TrainingData>(
  (ref) => kPreviewEnabled ? _sample : const TrainingData(),
);

const _sample = TrainingData(
  current: TrainingSession(
    title: SampleText('Weak-foot finishing', 'Dứt điểm bằng chân không thuận'),
    focus: SampleText(
      'Planted foot and follow-through',
      'Chân trụ và đà vung chân',
    ),
    drillsDone: 2,
    drillsTotal: 4,
    minutes: 25,
  ),
  drills: [
    Drill(
      SampleText('Cone weave at pace', 'Luồn cọc tốc độ'),
      8,
      'assets/home/dribbling.jpg',
      done: true,
    ),
    Drill(
      SampleText('Planted-foot shooting', 'Sút với chân trụ chuẩn'),
      10,
      'assets/home/shooting.jpg',
    ),
    Drill(
      SampleText('Wall pass rhythm', 'Chuyền tường theo nhịp'),
      7,
      'assets/home/ball.jpg',
    ),
  ],
  history: [
    PastSession(SampleText('First-touch control', 'Khống chế bước một'), 2),
    PastSession(SampleText('Sharp turns with the ball', 'Đổi hướng gắt'), 5),
  ],
);
