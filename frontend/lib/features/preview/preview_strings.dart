import 'package:arty/features/preview/person_selection_scenarios.dart';
import 'package:arty/features/preview/preview_scenarios.dart';
import 'package:arty/features/preview/video_input_scenarios.dart';
import 'package:material_ui/material_ui.dart';

/// Copy for the debug-only preview tools, in English and Vietnamese like the rest of the app
/// (DESIGN.md: no hard-coded UI copy in widgets).
///
/// It lives here, not in the ARB files, on purpose: ARB getters are part of the generated
/// localization class and would survive tree-shaking, so this text would end up in release builds.
/// Here nothing references it outside the preview feature, and the release scan proves it is gone.
class PreviewStrings {
  const PreviewStrings._(this._vi);

  final bool _vi;

  static PreviewStrings of(BuildContext context) =>
      PreviewStrings._(Localizations.localeOf(context).languageCode == 'vi');

  String _t(String en, String vi) => _vi ? vi : en;

  // Gallery
  String get galleryTitle => _t('Preview gallery', 'Thư viện xem trước');
  String get galleryIntro => _t(
    'Debug build only. Synthetic data and fake adapters; no real service is called.',
    'Chỉ bản debug. Dữ liệu synthetic và fake adapter; không gọi dịch vụ thật.',
  );
  String get sectionScreens => _t('Screens', 'Màn hình');
  String get sectionStates => _t('States', 'Trạng thái');
  String get sectionTools => _t('Tools', 'Công cụ');
  String get sectionPhone =>
      _t('Open on a phone (same Wi-Fi)', 'Mở trên điện thoại (cùng Wi-Fi)');
  String get tileHome => _t('Home (app shell)', 'Trang chủ (app shell)');
  String get tileNotFound => _t('Not found', 'Không tìm thấy');
  String get tileProbe =>
      _t('State probe (Hot Reload check)', 'Kiểm tra state (Hot Reload)');
  String get lanScan => _t(
    'Scan with the phone camera, or type the address.',
    'Quét bằng camera điện thoại hoặc gõ địa chỉ.',
  );
  String get lanLocalOnly => _t(
    'Local network only. Never expose this port to the Internet.',
    'Chỉ trong mạng nội bộ. Không mở port này ra Internet.',
  );
  String get lanNone => _t(
    'No LAN address was passed. Start the preview with scripts/preview.ps1 -Lan to show '
        'the address and QR code here.',
    'Chưa có địa chỉ LAN. Chạy preview bằng scripts/preview.ps1 -Lan để hiện địa chỉ '
        'và mã QR ở đây.',
  );
  String get qrLabel =>
      _t('QR code for the preview address', 'Mã QR cho địa chỉ xem trước');

  // States
  String scenarioName(PreviewScenario scenario) => switch (scenario) {
    PreviewScenario.loading => _t('loading', 'đang tải'),
    PreviewScenario.empty => _t('empty', 'trống'),
    PreviewScenario.error => _t('error', 'lỗi'),
    PreviewScenario.success => _t('success', 'thành công'),
  };
  String stateTitle(PreviewScenario scenario) =>
      '${_t('State', 'Trạng thái')} · ${scenarioName(scenario)}';

  // Video Input (S002)
  String get sectionPersonSelection => _t(
    'Person selection (proposed, not in the app)',
    'Chọn người (đề xuất, chưa có trong app)',
  );
  String personScenario(PersonScenario s) => switch (s) {
    PersonScenario.chooseNone => _t(
      'Choose · nobody chosen',
      'Chọn người · chưa chọn ai',
    ),
    PersonScenario.chooseOne => _t(
      'Choose · one chosen',
      'Chọn người · đã chọn một người',
    ),
    PersonScenario.chooseMissed => _t(
      'Choose · tap on nobody',
      'Chọn người · chạm chỗ trống',
    ),
    PersonScenario.chooseSingle => _t(
      'Choose · one person only',
      'Chọn người · chỉ có một người',
    ),
    PersonScenario.chooseReference => _t(
      'Choose · reference video',
      'Chọn người · video tham chiếu',
    ),
    PersonScenario.contact => _t('Ball contact', 'Mốc chạm bóng'),
    PersonScenario.contactCantTell => _t(
      'Ball contact · after "I can\'t tell"',
      'Mốc chạm bóng · sau "Không thấy rõ"',
    ),
    PersonScenario.measuring => _t('Measuring', 'Đang đo'),
    PersonScenario.lostAlike => _t(
      'Lost track · dressed alike',
      'Mất dấu · mặc giống nhau',
    ),
    PersonScenario.lostHidden => _t('Lost track · hidden', 'Mất dấu · bị che'),
    PersonScenario.lostReference => _t(
      'Lost track · reference video',
      'Mất dấu · video tham chiếu',
    ),
    PersonScenario.unreadableHdr => _t(
      'Unreadable · HDR',
      'Không đọc được · HDR',
    ),
    PersonScenario.unreadable => _t(
      'Unreadable · general',
      'Không đọc được · chung',
    ),
    PersonScenario.opening => _t('Opening the video', 'Đang mở video'),
    PersonScenario.chooseFrameFailed => _t(
      'Choose · a frame failed',
      'Chọn người · lỗi một khung hình',
    ),
    PersonScenario.contactFrameFailed => _t(
      'Ball contact · a frame failed',
      'Mốc chạm bóng · lỗi một khung hình',
    ),
    PersonScenario.measuringAngles => _t(
      'Measuring · angles',
      'Đang đo · tính góc',
    ),
    PersonScenario.nobodyAtMoment => _t(
      'No one to follow at a moment',
      'Không thấy người ở một lúc',
    ),
    PersonScenario.stoppedInBackground => _t(
      'Measuring stopped · app left',
      'Đã dừng đo · rời ứng dụng',
    ),
    PersonScenario.resultBoth => _t(
      'Result · both videos',
      'Kết quả · cả hai video',
    ),
    PersonScenario.resultPartial => _t(
      'Result · one measured in part',
      'Kết quả · một video đo một phần',
    ),
    PersonScenario.resultOneMissing => _t(
      'Result · one not measured',
      'Kết quả · một video chưa đo',
    ),
    PersonScenario.resultManyMissing => _t(
      'Result · many values missing',
      'Kết quả · thiếu nhiều số',
    ),
    // The other reasons go by their names: this list is for the team.
    _ => '${_t('Unreadable', 'Không đọc được')} · ${s.reason!.name}',
  };

  String get sectionVideoInput =>
      _t('Video input (SPEC-002)', 'Nhập video (SPEC-002)');
  String get tileRealVideoInput => _t(
    'Real screen (real picker and probe)',
    'Màn hình thật (picker và probe thật)',
  );
  String videoInputScenario(VideoInputScenario s) => switch (s) {
    VideoInputScenario.empty => _t('Empty', 'Trống'),
    VideoInputScenario.picking => _t('Waiting for picker', 'Đang chờ picker'),
    VideoInputScenario.validating => _t(
      'Checking a video',
      'Đang kiểm tra video',
    ),
    VideoInputScenario.oneClip => _t('One video added', 'Đã thêm một video'),
    VideoInputScenario.twoClips => _t('Both videos added', 'Đã thêm hai video'),
    VideoInputScenario.reviewNeedsAnswers => _t(
      'Review: answers needed',
      'Xem lại: cần trả lời',
    ),
    VideoInputScenario.invalidFile => _t('Not a video', 'Không phải video'),
    VideoInputScenario.unsupportedCodec => _t(
      'Unsupported codec',
      'Codec không hỗ trợ',
    ),
    VideoInputScenario.durationExceeded => _t(
      'Too long (> 60 s)',
      'Quá dài (> 60 giây)',
    ),
    VideoInputScenario.sizeExceeded => _t(
      'Too large (> 100 MB)',
      'Quá lớn (> 100 MB)',
    ),
    VideoInputScenario.permissionDenied => _t(
      'Access denied',
      'Không truy cập được tệp',
    ),
    VideoInputScenario.fullBodyWarning => _t(
      'Full body not visible',
      'Không thấy đủ cơ thể',
    ),
    VideoInputScenario.lowLightWarning => _t(
      'Low light warning',
      'Cảnh báo thiếu sáng',
    ),
    VideoInputScenario.missingConsent => _t(
      'Consent missing',
      'Thiếu đồng ý xử lý',
    ),
    VideoInputScenario.ready => _t('Ready', 'Sẵn sàng'),
    VideoInputScenario.rejected => _t('Rejected', 'Bị từ chối'),
  };

  // Probe
  String get probeTitle => _t('State probe', 'Kiểm tra state');
  String probeLabel(String label) =>
      _t('Source label: $label', 'Nhãn nguồn: $label');
  String probeWidgetCount(int n) =>
      _t('Widget state count: $n', 'Số đếm state của widget: $n');
  String probeRiverpodCount(int n) =>
      _t('Riverpod state count: $n', 'Số đếm state Riverpod: $n');
  String get probeIncrement => _t('Increment both', 'Tăng cả hai');
  String get probeHelp => _t(
    'Hot Reload keeps both counts. Hot Restart or a browser refresh resets them.',
    'Hot Reload giữ cả hai số đếm. Hot Restart hoặc refresh trình duyệt đặt lại về 0.',
  );

  // Toolbar
  String get showToolbar =>
      _t('Show preview toolbar', 'Hiện thanh công cụ xem trước');
  String get hideToolbar =>
      _t('Hide preview toolbar', 'Ẩn thanh công cụ xem trước');
  String get close => _t('Close', 'Đóng');
  String get notActive => _t(
    'Device Preview is not active in this build.',
    'Device Preview không hoạt động trong bản build này.',
  );
  String get device => _t('Device', 'Thiết bị');
  String get thisScreen => _t('This screen', 'Màn hình này');
  String get orientation => _t('Orientation', 'Hướng');
  String get portrait => _t('Portrait', 'Dọc');
  String get landscape => _t('Landscape', 'Ngang');
  String get theme => _t('Theme', 'Giao diện');
  String get system => _t('System', 'Hệ thống');
  String get light => _t('Light', 'Sáng');
  String get dark => _t('Dark', 'Tối');
  String get language => _t('Language', 'Ngôn ngữ');
  String get textSize => _t('Text size', 'Cỡ chữ');
  String get auto => _t('Auto', 'Tự động');
  String get gallery => _t('Gallery', 'Thư viện');
}
