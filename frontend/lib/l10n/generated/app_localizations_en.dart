// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'ARTY';

  @override
  String get homeTagline => 'Master the art of football.';

  @override
  String get homeFoundationNote =>
      'Foundation shell. Features arrive with later specifications.';

  @override
  String get notFoundTitle => 'Page not found';

  @override
  String get notFoundBody => 'This address does not exist in the app.';

  @override
  String get goHome => 'Back to home';

  @override
  String get stateLoadingTitle => 'Loading';

  @override
  String get stateLoadingBody => 'Please wait a moment.';

  @override
  String get stateEmptyTitle => 'Nothing here yet';

  @override
  String get stateEmptyBody => 'Add a short clip to begin.';

  @override
  String get stateErrorTitle => 'Could not complete';

  @override
  String get stateErrorBody => 'Something went wrong on our side. Try again.';

  @override
  String get stateRetry => 'Try again';

  @override
  String get stateSuccessTitle => 'Ready';

  @override
  String stateSuccessBody(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count items',
      one: '1 item',
    );
    return '$_temp0';
  }
}
