import 'package:material_ui/material_ui.dart';

/// Design tokens from docs/DESIGN.md §2 (proposed baseline, validate on real devices).
class ArtyColors {
  const ArtyColors._({
    required this.background,
    required this.surface,
    required this.text,
    required this.textSecondary,
    required this.accent,
    required this.onAccent,
    required this.warning,
    required this.error,
    required this.border,
  });

  final Color background;
  final Color surface;
  final Color text;
  final Color textSecondary;
  final Color accent;
  final Color onAccent;
  final Color warning;
  final Color error;
  final Color border;

  static const ArtyColors dark = ArtyColors._(
    background: Color(0xFF101820),
    surface: Color(0xFF1C2733),
    text: Color(0xFFF4F7FA),
    textSecondary: Color(0xFFB7C4D0),
    accent: Color(0xFF22C55E),
    onAccent: Color(0xFF101820),
    warning: Color(0xFFF59E0B),
    error: Color(0xFFEF4444),
    border: Color(0xFF344454),
  );

  /// Tokens for the current brightness, for the colours the Material scheme has no slot for.
  static ArtyColors of(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? dark : light;

  static const ArtyColors light = ArtyColors._(
    background: Color(0xFFF7F9FA),
    surface: Color(0xFFFFFFFF),
    text: Color(0xFF101820),
    textSecondary: Color(0xFF485767),
    accent: Color(0xFF15803D),
    onAccent: Color(0xFFFFFFFF),
    warning: Color(0xFF92400E),
    error: Color(0xFFB91C1C),
    border: Color(0xFFD9E1E6),
  );
}

/// Spacing scale (dp) from DESIGN.md: 4/8/12/16/24/32.
abstract final class Space {
  static const double xs = 4;
  static const double s = 8;
  static const double m = 12;
  static const double l = 16;
  static const double xl = 24;
  static const double xxl = 32;
}

ThemeData buildTheme(Brightness brightness) {
  final tokens = brightness == Brightness.dark
      ? ArtyColors.dark
      : ArtyColors.light;
  final scheme = ColorScheme(
    brightness: brightness,
    primary: tokens.accent,
    onPrimary: tokens.onAccent,
    secondary: tokens.accent,
    onSecondary: tokens.onAccent,
    error: tokens.error,
    onError: brightness == Brightness.dark
        ? ArtyColors.dark.background
        : Colors.white,
    surface: tokens.surface,
    onSurface: tokens.text,
    onSurfaceVariant: tokens.textSecondary,
    outline: tokens.border,
    outlineVariant: tokens.border,
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: tokens.background,
    dividerColor: tokens.border,
    appBarTheme: AppBarTheme(
      backgroundColor: tokens.background,
      foregroundColor: tokens.text,
      elevation: 0,
      scrolledUnderElevation: 0,
    ),
    cardTheme: CardThemeData(
      color: tokens.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: tokens.border),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(minimumSize: const Size(48, 48)),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(minimumSize: const Size(48, 48)),
    ),
  );
}
