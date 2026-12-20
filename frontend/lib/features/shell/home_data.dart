import 'package:arty/core/preview/preview_config.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

enum Technique { shooting, dribbling }

enum PromoAction { product, information }

class Promotion {
  const Promotion(
    this.id,
    this.title,
    this.highlight,
    this.image, {
    required this.action,
    this.sponsored = false,
    this.imageWidth = 1,
    this.focusY = 0,
  });

  final String id, title, highlight, image;
  final PromoAction action;
  final bool sponsored;
  // Square artwork sits to the right of the copy. Wide artwork fills the banner.
  final double imageWidth, focusY;
}

class AnalysisSummary {
  const AnalysisSummary(this.technique, this.time, this.score, this.image);
  final Technique technique;
  final DateTime time;
  final int score;
  final String image;
}

/// Ordered, oldest to newest, across four weeks. No score without measurements.
class SkillTrend {
  const SkillTrend(this.values) : assert(values.length >= 2);
  final List<double> values;
  int get score => values.last.round();
  int get delta => score - values.first.round();
}

class HomeData {
  const HomeData({
    this.avatar,
    this.skill,
    this.promos = const [],
    this.recent = const [],
    this.demo = false,
  });
  final String? avatar;
  final SkillTrend? skill;
  final List<Promotion> promos;

  /// Newest first.
  final List<AnalysisSummary> recent;
  final bool demo;
}

// Replace the data source when history, promotions and profile have APIs.
// A production installation always starts empty until then.
final homeProvider = FutureProvider<HomeData>((ref) async {
  if (!kPreviewEnabled) return const HomeData();
  return _sample(DateTime.now());
}, retry: (_, _) => null);

HomeData _sample(DateTime now) {
  final today = DateTime(now.year, now.month, now.day);
  return HomeData(
    demo: true,
    avatar: 'assets/home/player.jpg',
    skill: SkillTrend(const [
      68,
      68.4,
      68.8,
      68.7,
      69.7,
      69.4,
      69.7,
      70.25,
      70.5,
      70.35,
      71,
      71.65,
      72.3,
      71.95,
      71.7,
      72.1,
      71.95,
      73.35,
      73.15,
      73.45,
      74,
    ]),
    promos: const [
      Promotion(
        'velocity',
        'VELOCITY',
        'PRO',
        'assets/home/velocity.jpg',
        sponsored: true,
        action: PromoAction.product,
      ),
      Promotion(
        'match',
        'MATCH',
        'BALL',
        'assets/home/ball.jpg',
        imageWidth: .62,
        focusY: .95,
        sponsored: true,
        action: PromoAction.product,
      ),
      Promotion(
        'premium',
        'ARTY',
        'PREMIUM',
        'assets/home/dribbling.jpg',
        imageWidth: .56,
        focusY: .08,
        action: PromoAction.information,
      ),
    ],
    recent: [
      AnalysisSummary(
        Technique.shooting,
        today.add(const Duration(hours: 10, minutes: 24)),
        78,
        'assets/home/shooting.jpg',
      ),
      AnalysisSummary(
        Technique.dribbling,
        DateTime(now.year, now.month, now.day - 1, 16, 30),
        72,
        'assets/home/dribbling.jpg',
      ),
      AnalysisSummary(
        Technique.shooting,
        DateTime(now.year, now.month, now.day - 3, 9, 20),
        73,
        'assets/home/shooting.jpg',
      ),
    ],
  );
}
