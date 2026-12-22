import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// Semantic design tokens from docs/DESIGN.md §2 (Owner reference direction, 18/12/2026: dark
/// first, lime accent). Screens read these names through [ArtyColors.of] or the Material scheme
/// built in [buildTheme]; no colour literal belongs anywhere else in `lib/`.
///
/// Contrast was calculated from these exact values and is recorded in DESIGN.md. The lime fill
/// on a white surface is only 1.25:1, so on Light a lime button also carries [accentOutline].
class ArtyColors {
  const ArtyColors._({
    required this.background,
    required this.surface,
    required this.surfaceElevated,
    required this.border,
    required this.borderStrong,
    required this.text,
    required this.textSecondary,
    required this.accent,
    required this.onAccent,
    required this.accentText,
    required this.accentOutline,
    required this.success,
    required this.warning,
    required this.error,
    required this.scrim,
  });

  /// Screen.
  final Color background;

  /// Cards, sheets and app bars.
  final Color surface;

  /// Raised or selected surface.
  final Color surfaceElevated;

  /// Decorative divider. Not an edge a user must find: see [borderStrong].
  final Color border;

  /// Edge of an input, drop zone or control (at least 3:1 against [surface]).
  final Color borderStrong;

  final Color text;
  final Color textSecondary;

  /// Fill of the primary button and key highlights.
  final Color accent;

  /// Text and icons placed on [accent].
  final Color onAccent;

  /// The accent used as text, link or icon on [background] or [surface].
  final Color accentText;

  /// Edge of an [accent] fill on a light surface; transparent on dark.
  final Color accentOutline;

  final Color success;
  final Color warning;
  final Color error;

  /// Colour behind sheets and dialogs.
  final Color scrim;

  static const ArtyColors dark = ArtyColors._(
    background: Color(0xFF080D13),
    surface: Color(0xFF101820),
    surfaceElevated: Color(0xFF16212C),
    border: Color(0xFF26313B),
    borderStrong: Color(0xFF66788A),
    text: Color(0xFFF5F7FA),
    textSecondary: Color(0xFFA5AFBA),
    accent: Color(0xFFC1F83A),
    onAccent: Color(0xFF0B1118),
    accentText: Color(0xFFC1F83A),
    accentOutline: Color(0x00000000),
    success: Color(0xFF91DB43),
    warning: Color(0xFFF5B942),
    error: Color(0xFFFF646B),
    scrim: Color(0x99000000),
  );

  static const ArtyColors light = ArtyColors._(
    background: Color(0xFFF4F6F8),
    surface: Color(0xFFFFFFFF),
    surfaceElevated: Color(0xFFEBEFF3),
    border: Color(0xFFD5DCE3),
    borderStrong: Color(0xFF7A8794),
    text: Color(0xFF0E151C),
    textSecondary: Color(0xFF4A5662),
    accent: Color(0xFFC1F83A),
    onAccent: Color(0xFF0B1118),
    accentText: Color(0xFF3F6212),
    accentOutline: Color(0xFF3F6212),
    success: Color(0xFF3F7A12),
    warning: Color(0xFF8A5A00),
    error: Color(0xFFC62833),
    scrim: Color(0x660E151C),
  );

  /// Tokens for the current brightness, for the colours the Material scheme has no slot for.
  static ArtyColors of(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? dark : light;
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

/// Corner radii (dp) from DESIGN.md: 12–16.
abstract final class Radii {
  static const double control = 12;
  static const double card = 16;
}

/// Status and navigation bar icons for what is really behind them: a [background] of
/// `Brightness.dark` needs light icons. The system draws the bars; this only picks their colour.
/// Put it in an `AnnotatedRegion`, so that it follows the screen on top and is undone when that
/// screen is left.
SystemUiOverlayStyle systemOverlayFor(
  Brightness background, {
  Color? navigationBarColor,
}) {
  final dark = background == Brightness.dark;
  final icons = dark ? Brightness.light : Brightness.dark;
  return SystemUiOverlayStyle(
    // Edge to edge: the screen paints behind the bar.
    statusBarColor: Colors.transparent,
    statusBarIconBrightness: icons, // Android
    statusBarBrightness: background, // iOS
    systemNavigationBarColor:
        navigationBarColor ??
        (dark ? ArtyColors.dark : ArtyColors.light).background,
    systemNavigationBarIconBrightness: icons,
  );
}

ThemeData buildTheme(Brightness brightness) {
  final tokens = brightness == Brightness.dark
      ? ArtyColors.dark
      : ArtyColors.light;
  final dark = brightness == Brightness.dark;
  final scheme = ColorScheme(
    brightness: brightness,
    // Primary is the accent as TEXT and control colour (links, switches, checkboxes, outlined
    // buttons), so on Light it is the dark olive; the lime FILL is set on FilledButton below.
    primary: tokens.accentText,
    onPrimary: dark ? tokens.onAccent : Colors.white,
    secondary: tokens.accentText,
    onSecondary: dark ? tokens.onAccent : Colors.white,
    error: tokens.error,
    onError: dark ? tokens.onAccent : Colors.white,
    surface: tokens.surface,
    onSurface: tokens.text,
    onSurfaceVariant: tokens.textSecondary,
    surfaceContainerHighest: tokens.surfaceElevated,
    outline: tokens.borderStrong,
    outlineVariant: tokens.border,
    scrim: tokens.scrim,
  );
  final shape = RoundedRectangleBorder(
    borderRadius: BorderRadius.circular(Radii.control),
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
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      color: tokens.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(Radii.card),
        side: BorderSide(color: tokens.border),
      ),
    ),
    bottomSheetTheme: BottomSheetThemeData(
      backgroundColor: tokens.surface,
      surfaceTintColor: Colors.transparent,
      modalBackgroundColor: tokens.surface,
      modalBarrierColor: tokens.scrim,
      showDragHandle: true,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(48, 52),
        backgroundColor: tokens.accent,
        foregroundColor: tokens.onAccent,
        disabledBackgroundColor: tokens.surfaceElevated,
        disabledForegroundColor: tokens.textSecondary,
        shape: shape,
        side: BorderSide(color: tokens.accentOutline, width: 1.5),
        textStyle: const TextStyle(fontWeight: FontWeight.w700),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(48, 48),
        foregroundColor: tokens.text,
        side: BorderSide(color: tokens.borderStrong),
        shape: shape,
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        minimumSize: const Size(48, 48),
        foregroundColor: tokens.accentText,
        shape: shape,
      ),
    ),
    chipTheme: ChipThemeData(
      backgroundColor: tokens.surface,
      selectedColor: tokens.surfaceElevated,
      side: BorderSide(color: tokens.borderStrong),
      checkmarkColor: tokens.accentText,
      labelStyle: TextStyle(color: tokens.text),
      shape: shape,
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith(
        (states) => states.contains(WidgetState.selected)
            ? tokens.onAccent
            : tokens.textSecondary,
      ),
      trackColor: WidgetStateProperty.resolveWith(
        (states) => states.contains(WidgetState.selected)
            ? tokens.accent
            : tokens.surfaceElevated,
      ),
      trackOutlineColor: WidgetStateProperty.resolveWith(
        (states) => states.contains(WidgetState.selected)
            ? tokens.accentOutline
            : tokens.borderStrong,
      ),
    ),
    segmentedButtonTheme: SegmentedButtonThemeData(
      style: SegmentedButton.styleFrom(
        minimumSize: const Size(48, 48),
        foregroundColor: tokens.text,
        selectedBackgroundColor: tokens.surfaceElevated,
        selectedForegroundColor: tokens.accentText,
        side: BorderSide(color: tokens.borderStrong),
      ),
    ),
    progressIndicatorTheme: ProgressIndicatorThemeData(
      color: tokens.accentText,
      linearTrackColor: tokens.surfaceElevated,
    ),
  );
}

/// Home has a dark sports palette, independent of the system brightness. The bottom bar uses it
/// on every tab.
abstract final class HomeColors {
  static const background = Color(0xFF050A10);
  static const lime = Color(0xFFCCFF33);
  static const ink = Color(0xFF000000);
  static const primary = Color(0xFFFFFFFF);
  static const secondary = Color(0xFFA0A8B4);
  static const line = Color(0xFF333A43);
  static const overlay = Color(0x99000000);
}

/// Colours of the five main screens: Home's palette when the phone is dark, the Light tokens
/// when it is light, so that switching tabs does not shift the background. Home itself always
/// uses [dark].
class MainColors {
  const MainColors._({
    required this.background,
    required this.surface,
    required this.border,
    required this.text,
    required this.secondary,
    required this.accent,
    required this.onAccent,
    required this.accentText,
    required this.accentOutline,
  });

  final Color background;
  final Color surface;
  final Color border;
  final Color text;
  final Color secondary;

  /// Fill of the call to action.
  final Color accent;
  final Color onAccent;

  /// The accent used as text or icon on [background] or [surface].
  final Color accentText;

  /// Edge of an [accent] fill on a light surface.
  final Color accentOutline;

  static final MainColors dark = MainColors._(
    background: HomeColors.background,
    surface: ArtyColors.dark.surface,
    border: HomeColors.line,
    text: HomeColors.primary,
    secondary: HomeColors.secondary,
    accent: HomeColors.lime,
    onAccent: HomeColors.ink,
    accentText: HomeColors.lime,
    accentOutline: ArtyColors.dark.accentOutline,
  );

  static final MainColors light = MainColors._(
    background: ArtyColors.light.background,
    surface: ArtyColors.light.surface,
    border: ArtyColors.light.border,
    text: ArtyColors.light.text,
    secondary: ArtyColors.light.textSecondary,
    accent: ArtyColors.light.accent,
    onAccent: ArtyColors.light.onAccent,
    accentText: ArtyColors.light.accentText,
    accentOutline: ArtyColors.light.accentOutline,
  );

  static MainColors of(BuildContext context) =>
      Theme.of(context).brightness == Brightness.dark ? dark : light;
}
