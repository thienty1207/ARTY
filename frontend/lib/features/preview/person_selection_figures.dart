import 'dart:math' as math;

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:material_ui/material_ui.dart';

/// Shirt colours, taken from the theme's tokens.
enum Kit { yellow, white, red }

class DrawnFigure {
  const DrawnFigure(this.box, this.kit);

  /// Where the body is; the drawing stays inside it.
  final FoundPerson box;
  final Kit kit;
}

/// A drawn frame of a video: a pitch and simple figures. It stands where a real frame would be,
/// looks the same in both themes (a video does not follow the theme) and shows no real person.
class DrawnFrame extends StatelessWidget {
  const DrawnFrame({super.key, required this.figures, this.kick});

  final List<DrawnFigure> figures;

  /// With a value from 0 to 1, the first figure swings a leg and meets a ball at 0.5.
  final double? kick;

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: CustomPaint(size: Size.infinite, painter: _Pitch(figures, kick)),
  );
}

class _Pitch extends CustomPainter {
  const _Pitch(this.figures, this.kick);

  final List<DrawnFigure> figures;
  final double? kick;

  static const _tokens = ArtyColors.dark;

  @override
  void paint(Canvas canvas, Size size) {
    final grass = Color.lerp(_tokens.success, _tokens.background, 0.68)!;
    final stripe = Color.lerp(_tokens.success, _tokens.background, 0.73)!;
    final sky = _tokens.surfaceElevated;
    final horizon = size.height * 0.18;
    canvas.drawRect(Offset.zero & size, Paint()..color = grass);
    canvas.drawRect(
      Rect.fromLTWH(0, 0, size.width, horizon),
      Paint()..color = sky,
    );
    var top = horizon;
    var band = size.height * 0.07;
    for (var i = 0; top < size.height; i++) {
      if (i.isOdd) {
        canvas.drawRect(
          Rect.fromLTWH(0, top, size.width, band),
          Paint()..color = stripe,
        );
      }
      top += band;
      band *= 1.25;
    }
    final line = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2
      ..color = _tokens.textSecondary.withValues(alpha: 0.7);
    canvas.drawLine(
      Offset(0, size.height * 0.56),
      Offset(size.width, size.height * 0.50),
      line,
    );
    canvas.drawOval(
      Rect.fromCenter(
        center: Offset(size.width * 0.5, size.height * 0.54),
        width: size.width * 0.4,
        height: size.height * 0.12,
      ),
      line,
    );
    for (var i = 0; i < figures.length; i++) {
      _figure(canvas, size, figures[i], i == 0 ? kick : null);
    }
  }

  void _figure(Canvas canvas, Size frame, DrawnFigure figure, double? swing) {
    final box = figure.box;
    final rect = Rect.fromLTRB(
      box.left * frame.width,
      box.top * frame.height,
      box.right * frame.width,
      box.bottom * frame.height,
    );
    Offset at(double x, double y) =>
        rect.topLeft + Offset(rect.width * x, rect.height * y);
    final shirt = switch (figure.kit) {
      Kit.yellow => _tokens.warning,
      Kit.white => _tokens.text,
      Kit.red => _tokens.error,
    };
    final thick = math.min(rect.width * 0.2, rect.height * 0.09);
    Paint limb(Color color, [double factor = 1]) => Paint()
      ..strokeCap = StrokeCap.round
      ..strokeWidth = thick * factor
      ..color = color;

    final skin = Color.lerp(_tokens.warning, _tokens.text, 0.55)!;
    final shorts = _tokens.background;
    canvas.drawCircle(
      at(0.5, 0.09),
      math.min(rect.height * 0.085, rect.width * 0.3),
      Paint()..color = skin,
    );
    canvas.drawLine(at(0.34, 0.24), at(0.12, 0.46), limb(skin, 0.7));
    canvas.drawLine(at(0.66, 0.24), at(0.88, 0.42), limb(skin, 0.7));
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromPoints(at(0.28, 0.18), at(0.72, 0.54)),
        Radius.circular(thick),
      ),
      Paint()..color = shirt,
    );
    canvas.drawLine(at(0.40, 0.56), at(0.26, 0.76), limb(shorts, 1.2));
    canvas.drawLine(at(0.26, 0.76), at(0.20, 0.95), limb(skin));
    // The other leg: still, or swinging from behind through the ball.
    final phase = swing == null ? 0.0 : (swing - 0.5) * 2;
    final knee = swing == null
        ? at(0.72, 0.75)
        : at(0.66 + 0.16 * phase, 0.75 - 0.04 * phase.abs());
    final foot = swing == null
        ? at(0.80, 0.95)
        : at(0.82 + 0.40 * phase, 0.93 - 0.16 * phase.abs());
    canvas.drawLine(at(0.60, 0.56), knee, limb(shorts, 1.2));
    canvas.drawLine(knee, foot, limb(skin));
    if (swing != null) {
      final radius = rect.width * 0.11;
      final ball = at(0.82, 0.93) + Offset(radius + thick / 2, 0);
      // After contact the ball leaves.
      final flight = math.max(0.0, phase);
      canvas.drawCircle(
        ball + Offset(rect.width * flight, -rect.height * 0.1 * flight),
        radius,
        Paint()..color = _tokens.text,
      );
    }
  }

  @override
  bool shouldRepaint(_Pitch old) => old.figures != figures || old.kick != kick;
}
