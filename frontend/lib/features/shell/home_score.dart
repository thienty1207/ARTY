import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

class ScoreValue extends StatelessWidget {
  const ScoreValue(
    this.score, {
    super.key,
    this.large = false,
    this.color = HomeColors.primary,
    this.mutedColor = HomeColors.secondary,
  });
  final int score;
  final bool large;
  final Color color;
  final Color mutedColor;

  @override
  Widget build(BuildContext context) => Text.rich(
    TextSpan(
      children: [
        TextSpan(
          text: '$score',
          style: TextStyle(
            color: color,
            fontWeight: FontWeight.w900,
            fontSize: large ? 60 : 29,
            shadows: [Shadow(color: color, offset: const Offset(1, 0))],
            letterSpacing: large ? -2.4 : -.8,
            height: 1,
          ),
        ),
        TextSpan(
          text: ' /100',
          style: TextStyle(
            color: mutedColor,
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
        TrendDelta(trend),
      ],
    );
    final chart = SizedBox(height: 96, child: ScoreChart(trend.values));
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

/// The change over the four weeks, with an arrow so that it does not rest on colour.
class TrendDelta extends StatelessWidget {
  const TrendDelta(
    this.trend, {
    super.key,
    this.color = HomeColors.lime,
    this.mutedColor = HomeColors.secondary,
  });
  final SkillTrend trend;
  final Color color;
  final Color mutedColor;

  @override
  Widget build(BuildContext context) {
    final delta = trend.delta;
    return Wrap(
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
              color: color,
              size: 19,
            ),
            Text(
              delta > 0 ? '+$delta' : '$delta',
              style: TextStyle(
                fontSize: 17,
                color: color,
                fontWeight: FontWeight.bold,
              ),
            ),
          ],
        ),
        Text(
          AppLocalizations.of(context).homeTrend,
          style: TextStyle(fontSize: 15, color: mutedColor),
        ),
      ],
    );
  }
}

/// The four-week line. It fills the box it is given and reads out its first and last value.
class ScoreChart extends StatelessWidget {
  const ScoreChart(
    this.values, {
    super.key,
    this.color = HomeColors.lime,
    this.gridColor = HomeColors.line,
  });
  final List<double> values;
  final Color color;
  final Color gridColor;

  @override
  Widget build(BuildContext context) => Semantics(
    label: AppLocalizations.of(context)
        .progressChartLabel(values.first.round(), values.last.round()),
    child: CustomPaint(
      size: Size.infinite,
      painter: _Sparkline(values, color, gridColor),
    ),
  );
}

class _Sparkline extends CustomPainter {
  _Sparkline(this.values, this.color, this.gridColor);
  final List<double> values;
  final Color color;
  final Color gridColor;
  @override
  void paint(Canvas canvas, Size size) {
    final floor = values.reduce(math.min);
    final span = values.reduce(math.max) - floor;
    final grid = Paint()..color = gridColor;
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
          colors: [color.withValues(alpha: .38), color.withValues(alpha: 0)],
        ).createShader(Offset.zero & size),
    );
    canvas.drawPath(
      path,
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round
        ..color = color,
    );
    canvas.drawCircle(
      end,
      6,
      Paint()
        ..color = color.withValues(alpha: .6)
        ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 5),
    );
    canvas.drawCircle(end, 4, Paint()..color = color);
  }

  @override
  bool shouldRepaint(_Sparkline old) =>
      old.values != values || old.color != color || old.gridColor != gridColor;
}
