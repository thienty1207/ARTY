// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Vietnamese (`vi`).
class AppLocalizationsVi extends AppLocalizations {
  AppLocalizationsVi([String locale = 'vi']) : super(locale);

  @override
  String get appTitle => 'ARTY';

  @override
  String get homeTagline => 'Làm chủ nghệ thuật bóng đá.';

  @override
  String get homeFoundationNote =>
      'Khung nền tảng. Các tính năng sẽ có ở những SPEC sau.';

  @override
  String get notFoundTitle => 'Không tìm thấy trang';

  @override
  String get notFoundBody => 'Địa chỉ này không có trong ứng dụng.';

  @override
  String get goHome => 'Về trang chủ';

  @override
  String get stateLoadingTitle => 'Đang tải';

  @override
  String get stateLoadingBody => 'Vui lòng chờ một chút.';

  @override
  String get stateEmptyTitle => 'Chưa có gì ở đây';

  @override
  String get stateEmptyBody => 'Chọn clip ngắn để bắt đầu.';

  @override
  String get stateErrorTitle => 'Không thể hoàn thành';

  @override
  String get stateErrorBody => 'Có sự cố ở phía chúng tôi. Hãy thử lại.';

  @override
  String get stateRetry => 'Thử lại';

  @override
  String get stateSuccessTitle => 'Sẵn sàng';

  @override
  String stateSuccessBody(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count mục',
    );
    return '$_temp0';
  }
}
