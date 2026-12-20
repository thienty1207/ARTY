import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

class ScoreValue extends StatelessWidget {
  const ScoreValue(this.score, {super.key, this.large = false});
  final int score;
  final bool large;

  @override
  Widget build(BuildContext context) => Text.rich(
    TextSpan(
      children: [
        TextSpan(
          text: '$score',
          style: TextStyle(
            color: HomeColors.primary,
            fontWeight: FontWeight.w900,
            fontSize: large ? 60 : 29,
            shadows: const [
              Shadow(color: HomeColors.primary, offset: Offset(1, 0)),
            ],
            letterSpacing: large ? -2.4 : -.8,
            height: 1,
          ),
        ),
        TextSpan(
          text: ' /100',
          style: TextStyle(
            color: HomeColors.secondary,
            fontWeight: FontWeight.w500,
            fontSize: large ? 22 : 15,
            height: 1,
          ),
        ),
      ],
    ),
    semanticsLabel: '$score/100',
  );
}

class HomeScore extends StatelessWidget {
  const HomeScore(this.trend, {super.key});
  final SkillTrend trend;

  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final delta = trend.delta;
    final summary = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          t.homeScore,
          style: const TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.w700,
            height: 1.2,
          ),
        ),
        const SizedBox(height: 5),
        ScoreValue(trend.score, large: true),
        const SizedBox(height: 6),
        Wrap(
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 5,
          children: [
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(
                  delta > 0
                      ? Icons.north_east
                      : delta < 0
                      ? Icons.south_east
                      : Icons.east,
                  color: HomeColors.lime,
                  size: 19,
                ),
                Text(
                  delta > 0 ? '+$delta' : '$delta',
                  style: const TextStyle(
                    fontSize: 17,
                    color: HomeColors.lime,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ],
            ),
            Text(
              t.homeTrend,
              style: const TextStyle(fontSize: 15, color: HomeColors.secondary),
            ),
          ],
        ),
      ],
    );
    final chart = SizedBox(
      height: 96,
      child: CustomPaint(painter: _Sparkline(trend.values)),
    );
    return LayoutBuilder(
      builder: (context, box) {
        final scale = MediaQuery.textScalerOf(context).scale(16) / 16;
        if (box.maxWidth < 280 * scale) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [summary, const SizedBox(height: 12), chart],
          );
        }
        return Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            SizedBox(
              width: math.max(box.maxWidth * .42, 145 * scale),
              child: summary,
            ),
            Expanded(child: chart),
          ],
        );
      },
    );
  }
}

class _Sparkline extends CustomPainter {
  _Sparkline(this.values);
  final List<double> values;
  @override
  void paint(Canvas canvas, Size size) {
    final floor = values.reduce(math.min);
    final span = values.reduce(math.max) - floor;
    final grid = Paint()..color = HomeColors.line;
    for (int j = 0; j < 4; j++) {
      final y = 4 + (size.height - 10) * j / 3;
      for (double x = 1; x < size.width - 6; x += 5) {
        canvas.drawLine(Offset(x, y), Offset(x + 3, y), grid);
      }
    }
    final path = Path();
    late Offset end;
    for (int i = 0; i < values.length; i++) {
      final f = span == 0 ? .5 : (values[i] - floor) / span;
      end = Offset(
        2 + (size.width - 10) * i / (values.length - 1),
        size.height - 14 - (size.height - 27) * f,
      );
      if (i == 0) {
        path.moveTo(end.dx, end.dy);
      } else {
        path.lineTo(end.dx, end.dy);
      }
    }
    final area = Path.from(path)
      ..lineTo(end.dx, size.height)
      ..lineTo(2, size.height)
      ..close();
    canvas.drawPath(
      area,
      Paint()
        ..shader = LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [
            HomeColors.lime.withValues(alpha: .38),
            HomeColors.lime.withValues(alpha: 0),
          ],
        ).createShader(Offset.zero & size),
    );
    canvas.drawPath(
      path,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round
        ..color = HomeColors.lime,
    );
    canvas.drawCircle(
      end,
      6,
      Paint()
        ..color = HomeColors.lime.withValues(alpha: .6)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 5),
    );
    canvas.drawCircle(end, 4, Paint()..color = HomeColors.lime);
  }

  @override
  bool shouldRepaint(_Sparkline old) => old.values != values;
}
