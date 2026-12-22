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
  String get homeNewAnalysis => 'Phân tích kỹ thuật';

  @override
  String get homeScore => 'Điểm kỹ năng';

  @override
  String get homeTrend => 'trong 4 tuần';

  @override
  String get homeRecent => 'Phân tích gần đây';

  @override
  String get homePause => 'Dừng chuyển banner';

  @override
  String get homeResume => 'Tiếp tục chuyển banner';

  @override
  String get homeAll => 'Xem tất cả';

  @override
  String get homeHistory => 'Tất cả phân tích';

  @override
  String get homeToday => 'Hôm nay';

  @override
  String get homeYesterday => 'Hôm qua';

  @override
  String get homeShooting => 'Dứt điểm';

  @override
  String get homeDribbling => 'Rê bóng';

  @override
  String get homeTab => 'Trang chủ';

  @override
  String get homeAnalyze => 'Phân tích';

  @override
  String get homeTraining => 'Tập luyện';

  @override
  String get homeProgress => 'Tiến độ';

  @override
  String get homeProfile => 'Hồ sơ';

  @override
  String get homeAlerts => 'Thông báo';

  @override
  String get homeNoAlerts => 'Chưa có thông báo.';

  @override
  String get homeNotAvailable => 'Mục này chưa khả dụng.';

  @override
  String get homeSponsored => 'Tài trợ';

  @override
  String get homeShop => 'Mua ngay';

  @override
  String get homeDiscover => 'Tìm hiểu';

  @override
  String get homeDemo => 'Dữ liệu mẫu để xem trước.';

  @override
  String get homeNoScore => 'Chưa có điểm';

  @override
  String get homeFailed => 'Không tải được thông tin trang chủ.';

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

  @override
  String get viTitle => 'Phân tích mới';

  @override
  String get viSkillLabel => 'Kỹ thuật';

  @override
  String get viSkillShooting => 'Dứt điểm cơ bản';

  @override
  String get viFootLabel => 'Chân thuận';

  @override
  String get viFootLeft => 'Trái';

  @override
  String get viFootRight => 'Phải';

  @override
  String get viYourVideo => 'Video của bạn';

  @override
  String get viReferenceVideo => 'Video tham chiếu';

  @override
  String get viYourVideoHint => 'Clip bạn thực hiện kỹ thuật.';

  @override
  String get viReferenceHint =>
      'Clip kỹ thuật bạn muốn so sánh. Chỉ dùng clip bạn có quyền sử dụng.';

  @override
  String get viChoose => 'Chọn video';

  @override
  String get viReplace => 'Thay';

  @override
  String get viRemove => 'Xóa';

  @override
  String get viPreview => 'Xem trước';

  @override
  String get viDismiss => 'Đóng thông báo';

  @override
  String get viPicking => 'Đang chờ trình chọn video…';

  @override
  String get viReading => 'Đang kiểm tra video…';

  @override
  String get viMeasuring => 'Đang kiểm tra độ sáng…';

  @override
  String viDurationSeconds(String seconds) {
    return '$seconds giây';
  }

  @override
  String viSizeMegabytes(String megabytes) {
    return '$megabytes MB';
  }

  @override
  String get viPortrait => 'dọc';

  @override
  String get viLandscape => 'ngang';

  @override
  String get viStatusChecked => 'Đã trả lời cả 3 câu hỏi';

  @override
  String get viStatusRejected => 'Không dùng được';

  @override
  String get viStatusNeedsAnswers => 'Cần bạn trả lời';

  @override
  String get viStatusSuggestions => 'Sẵn sàng, có khuyến nghị';

  @override
  String get viStatusActionRequired => 'Cần xử lý';

  @override
  String get viStatusProcessing => 'Đang xử lý';

  @override
  String get viStatusReadyClip => 'Sẵn sàng';

  @override
  String viThumbnailLabel(String clip, String duration) {
    return '$clip: ảnh thu nhỏ, $duration';
  }

  @override
  String get viRejEmptyFile => 'Tệp trống. Hãy chọn video khác.';

  @override
  String get viRejNotAVideo =>
      'Tệp này không phải video mà ARTY đọc được. Hãy chọn video MP4 hoặc MOV quay bằng điện thoại.';

  @override
  String get viRejUnreadable =>
      'Không mở được video này. Có thể tệp bị hỏng hoặc định dạng điện thoại không phát được. Hãy thử video khác.';

  @override
  String get viRejCorruptFile =>
      'Tệp video có vẻ bị hỏng hoặc chưa đầy đủ. Hãy sao chép lại hoặc chọn video khác.';

  @override
  String get viRejAccessDenied =>
      'ARTY không truy cập được tệp này. Hãy chọn lại từ trình chọn video.';

  @override
  String get viRejTimedOut =>
      'Đọc video mất quá nhiều thời gian. Hãy thử lại hoặc chọn clip ngắn hơn.';

  @override
  String get viRejNoVideoTrack =>
      'Tệp này có tiếng nhưng không có hình. Hãy chọn một video.';

  @override
  String get viRejDurationUnreadable =>
      'Không đọc được độ dài video này. Hãy chọn video khác.';

  @override
  String get viRejDurationInvalid =>
      'Video này không có độ dài hợp lệ. Hãy chọn video khác.';

  @override
  String viRejDurationExceeded(
    int limitSeconds,
    int minSeconds,
    int maxSeconds,
  ) {
    return 'Video dài hơn $limitSeconds giây. Hãy cắt còn tối đa $limitSeconds giây, tốt nhất $minSeconds–$maxSeconds giây.';
  }

  @override
  String viRejSizeExceeded(int limitMegabytes) {
    return 'Video lớn hơn $limitMegabytes MB. Hãy chọn bản quay ngắn hơn hoặc chất lượng thấp hơn.';
  }

  @override
  String get viRejDimensionsUnreadable =>
      'Không đọc được kích thước hình của video này. Hãy chọn video khác.';

  @override
  String get viRejContainerUnsupported =>
      'ARTY chỉ nhận video MP4 và MOV. Hãy chọn một trong hai loại đó.';

  @override
  String get viRejCodecUnsupported =>
      'Điện thoại này không phát được định dạng video này. Hãy quay lại bằng định dạng phổ biến (H.264 hoặc HEVC) hoặc chọn video khác.';

  @override
  String get viRejMetadataInvalid =>
      'Thông tin máy đọc được về video này không hợp lệ nên ARTY không thể dùng. Hãy chọn video khác.';

  @override
  String viFlagShorter(int minSeconds) {
    return 'Ngắn hơn $minSeconds giây: clip quá ngắn cho ít dữ liệu để so sánh.';
  }

  @override
  String viFlagLonger(int maxSeconds) {
    return 'Dài hơn $maxSeconds giây: clip chỉ một lần thực hiện sẽ so sánh tốt hơn.';
  }

  @override
  String viFlagDecodeUnknown(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other:
          'ARTY chưa xác nhận được điện thoại này phát được định dạng video.',
      two: 'ARTY chưa xác nhận được điện thoại này phát được định dạng của hai video.',
    );
    return '$_temp0';
  }

  @override
  String viFlagLowLightMeasured(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'Hình ảnh có vẻ tối.',
      two: 'Hình ảnh của cả hai video có vẻ tối.',
    );
    return '$_temp0 Hãy quay ở nơi sáng hơn nếu có thể.';
  }

  @override
  String get viFlagLowLightReported =>
      'Bạn cho biết ánh sáng chưa đủ. Hãy quay ở nơi sáng hơn nếu có thể.';

  @override
  String viFlagNotFullBody(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'Bạn cho biết không thấy đủ cả cơ thể. Hãy chọn hoặc quay clip thấy từ đầu đến chân trong suốt động tác.',
      two: 'Bạn cho biết cả hai video đều không thấy đủ cơ thể. Hãy chọn hoặc quay các clip thấy từ đầu đến chân trong suốt động tác.',
    );
    return '$_temp0';
  }

  @override
  String viFlagFullBodyUnsure(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'Bạn chưa chắc thấy đủ cả cơ thể. Hãy xem lại clip hoặc chọn clip thấy từ đầu đến chân.',
      two: 'Bạn chưa chắc cả hai video thấy đủ cơ thể. Hãy xem lại hoặc chọn các clip thấy từ đầu đến chân.',
    );
    return '$_temp0';
  }

  @override
  String viFlagNotSinglePerson(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'Bạn cho biết có hơn một người trong clip. Hãy dùng clip chỉ có bạn hoặc chỉ có người bạn muốn so sánh.',
      two: 'Bạn cho biết cả hai clip đều có hơn một người. Hãy dùng các clip chỉ có bạn hoặc chỉ có người bạn muốn so sánh.',
    );
    return '$_temp0';
  }

  @override
  String viFlagSinglePersonUnsure(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'Bạn chưa chắc chỉ có một người trong clip. Hãy xem lại hoặc chọn clip khác.',
      two: 'Bạn chưa chắc mỗi clip chỉ có một người. Hãy xem lại cả hai hoặc chọn clip khác.',
    );
    return '$_temp0';
  }

  @override
  String get viFlagAngleMismatch =>
      'Bạn cho biết hai clip quay từ góc khác nhau. So sánh tốt nhất khi hai clip có góc quay tương tự, ví dụ cùng quay từ bên hông.';

  @override
  String get viFlagAngleUnsure =>
      'Bạn chưa chắc hai góc quay tương tự nhau. So sánh tốt nhất khi góc quay tương tự.';

  @override
  String get viSourceMeasured => 'Đo được';

  @override
  String get viSourceReported => 'Bạn cho biết';

  @override
  String get viSourceUnknown => 'Chưa rõ';

  @override
  String get viScopeBoth => 'Cả hai video';

  @override
  String get viScopeSession => 'Hai video khi so sánh';

  @override
  String get viQSinglePerson => 'Trong clip chỉ có một người?';

  @override
  String get viQFullBody =>
      'Thấy cả cơ thể từ đầu đến chân trong suốt động tác, không bị che khuất?';

  @override
  String get viQLighting => 'Đủ sáng để nhìn rõ cơ thể?';

  @override
  String get viQAngle => 'Hai clip được quay từ góc tương tự nhau?';

  @override
  String get viYes => 'Có';

  @override
  String get viNo => 'Không';

  @override
  String get viUnsure => 'Không chắc';

  @override
  String get viRightsHeadlinePersonal => 'Dùng video của chính bạn';

  @override
  String get viRightsHeadlineReference => 'Dùng video tham chiếu';

  @override
  String get viRightsCheckboxPersonal =>
      'Tôi xuất hiện trong video này, hoặc những người trong video đã cho phép, và tôi được dùng nó trong ARTY.';

  @override
  String get viRightsCheckboxReference =>
      'Tôi có quyền sử dụng video tham chiếu này để phân tích luyện tập của riêng tôi.';

  @override
  String get viRightsNote =>
      'Video ở lại trên điện thoại này. Không có gì được tải lên.';

  @override
  String get viRightsContinue => 'Tiếp tục';

  @override
  String get viRightsCancel => 'Hủy';

  @override
  String get viRightsConfirmed => 'Đã xác nhận quyền';

  @override
  String get viRightsMissing => 'Chưa xác nhận quyền';

  @override
  String get viRightsConfirmAction => 'Xác nhận quyền';

  @override
  String get viConsentTitle => 'Phân tích trên điện thoại này';

  @override
  String get viConsentBody =>
      'Cho phép ARTY phân tích hai clip này trên điện thoại, ví dụ đo độ sáng. Không có gì được tải lên hay gửi cho ai. Bạn có thể rút lại bất cứ lúc nào, và ARTY sẽ hỏi lại nếu bạn đổi video.';

  @override
  String get viConsentCheckbox =>
      'Tôi cho phép ARTY phân tích clip của tôi trên điện thoại này.';

  @override
  String get viPrepare => 'Chuẩn bị để phân tích';

  @override
  String get viBlockersTitle => 'Còn thiếu';

  @override
  String viBlockerClipMissing(Object clip) {
    return '$clip: hãy chọn một video.';
  }

  @override
  String viBlockerClipRejected(Object clip) {
    return '$clip: video này không dùng được. Hãy thay video khác.';
  }

  @override
  String viBlockerRights(Object clip) {
    return '$clip: hãy xác nhận bạn có quyền sử dụng.';
  }

  @override
  String viBlockerAnswers(Object clip) {
    return '$clip: hãy trả lời các câu hỏi.';
  }

  @override
  String viBlockerSinglePerson(Object clip) {
    return '$clip: phải có đúng một người.';
  }

  @override
  String viBlockerFullBody(Object clip) {
    return '$clip: phải thấy cả cơ thể từ đầu đến chân. Hãy chọn hoặc quay clip khác.';
  }

  @override
  String get viBlockerConsent => 'Hãy cho phép phân tích trên điện thoại này.';

  @override
  String get viBlockerFoot => 'Hãy chọn chân thuận.';

  @override
  String get viBlockerAngle =>
      'Hãy cho biết hai clip có góc quay tương tự không.';

  @override
  String get viBlockerChecks => 'Hãy chờ các bước kiểm tra hoàn tất.';

  @override
  String get viReadyTitle => 'Video đã sẵn sàng';

  @override
  String get viReadyBody =>
      'Cả hai clip đã được kiểm tra và chuẩn bị trên điện thoại này. Phiên bản này chưa có bước phân tích. Không có gì được tải lên.';

  @override
  String viPreviewTitle(String clip) {
    return '$clip: xem trước';
  }

  @override
  String get viPlay => 'Phát';

  @override
  String get viPause => 'Tạm dừng';

  @override
  String get viClose => 'Đóng';

  @override
  String get viPreviewError => 'Không phát được video này ở đây.';

  @override
  String get viPreviewLoading => 'Đang mở video…';

  @override
  String viStepLabel(int current, int total, String name) {
    return 'Bước $current/$total: $name';
  }

  @override
  String get viStepAdd => 'Thêm video';

  @override
  String get viStepReview => 'Xem lại';

  @override
  String get viStepConfirm => 'Xác nhận';

  @override
  String get viAddHeading => 'Thêm video của bạn';

  @override
  String get viAddSub => 'So sánh kỹ thuật của bạn với một clip tham chiếu.';

  @override
  String viLimitsLine(
    int limitSeconds,
    int limitMegabytes,
    int minSeconds,
    int maxSeconds,
  ) {
    return 'Tối đa $limitSeconds giây và $limitMegabytes MB mỗi clip. Dài $minSeconds–$maxSeconds giây là tốt nhất.';
  }

  @override
  String get viTipsTitle => 'Mẹo quay video';

  @override
  String get viTip1 => 'Quay từ bên cạnh, thấy cả cơ thể từ đầu đến chân.';

  @override
  String get viTip2 => 'Giữ điện thoại cố định, ngang hông.';

  @override
  String get viTip3 => 'Quay nơi đủ sáng và chỉ có một người trong khung hình.';

  @override
  String get viTip4 => 'Quay hai clip từ góc tương tự nhau.';

  @override
  String get viContinue => 'Tiếp tục';

  @override
  String get viBack => 'Quay lại';

  @override
  String get viAddNeedBoth => 'Hãy thêm cả hai video để tiếp tục.';

  @override
  String get viAddFixRejected => 'Hãy thay video không dùng được để tiếp tục.';

  @override
  String get viReviewHeading => 'Xem lại các video';

  @override
  String get viReviewSub =>
      'Xem từng clip rồi trả lời ba câu hỏi ngắn. ARTY chưa tự kiểm tra các mục này: câu trả lời được ghi nhận là của bạn.';

  @override
  String get viAnswerQuestions => 'Trả lời câu hỏi';

  @override
  String get viEditAnswers => 'Sửa câu trả lời';

  @override
  String get viHideAnswers => 'Ẩn câu trả lời';

  @override
  String viQuestionsProgress(int answered, int total) {
    return 'Đã trả lời $answered/$total';
  }

  @override
  String viQuestionsTitle(String clip) {
    return '$clip: câu hỏi chất lượng';
  }

  @override
  String get viReviewNeedAnswers =>
      'Hãy trả lời câu hỏi cho cả hai video để tiếp tục.';

  @override
  String get viConfirmHeading => 'Xác nhận và chuẩn bị';

  @override
  String get viConfirmSub =>
      'Kiểm tra tóm tắt rồi chuẩn bị video trên điện thoại này.';

  @override
  String get viSummaryTitle => 'Hai video đã chọn';

  @override
  String get viQualityTitle => 'Kiểm tra chất lượng';

  @override
  String get viQualityNone => 'Không phát hiện vấn đề.';

  @override
  String get viFix => 'Sửa';

  @override
  String get viRejectedTitle => 'Chưa thể so sánh các video này';

  @override
  String get viRejectedBody =>
      'ARTY không thể dùng ít nhất một video. Hãy thay video đó rồi thử lại. Không có gì được tải lên.';

  @override
  String viRejectedWhich(String videos) {
    return 'Cần sửa: $videos.';
  }

  @override
  String get viReplaceVideo => 'Thay video';

  @override
  String get viEditVideos => 'Sửa video';

  @override
  String get viEdit => 'Sửa';

  @override
  String get viFlagLowLightUnsure =>
      'Bạn chưa chắc ánh sáng đã đủ. Hãy xem lại cơ thể có hiện rõ không, hoặc quay ở nơi sáng hơn.';

  @override
  String viBlockerReplacement(String clip) {
    return '$clip: video mới chưa được thêm. Hãy thử lại hoặc giữ video hiện tại.';
  }

  @override
  String viBlockerRole(String clip) {
    return '$clip: hãy cho biết đây là video nào.';
  }

  @override
  String get viReplaceKeptOld => 'Video trước đó vẫn đang được chọn.';

  @override
  String get viTryAgain => 'Thử lại';

  @override
  String get viKeepCurrent => 'Giữ video hiện tại';

  @override
  String get viFixReplacement =>
      'Hãy thử lại hoặc giữ video hiện tại để tiếp tục.';

  @override
  String get viRecoveredText =>
      'ARTY bị đóng khi bạn đang chọn video, và video này được lấy lại. Đây là video nào?';

  @override
  String get viRecoveredPersonal => 'Là video của tôi';

  @override
  String get viRecoveredReference => 'Là video tham chiếu';

  @override
  String viActionFor(String action, String clip) {
    return '$action: $clip';
  }

  @override
  String viAddNeedOne(String clip) {
    return 'Còn thiếu: $clip.';
  }

  @override
  String get homeEmptyTitle => 'Chưa có phân tích nào';

  @override
  String get homeEmptyBody =>
      'Phân tích đầu tiên sẽ hiện ở đây. Không có gì hiện ra cho đến khi bạn có kết quả thật.';

  @override
  String get analyzeSubtitle => 'Chọn cách phân tích';

  @override
  String get analyzeIdolTitle => 'So sánh với thần tượng';

  @override
  String get analyzeIdolBody =>
      'So sánh kỹ thuật của bạn với video tham chiếu.';

  @override
  String get analyzeMineTitle => 'Phân tích kỹ thuật của tôi';

  @override
  String get analyzeMineBody => 'Nhận xét từ một video của bạn.';

  @override
  String get analyzeSelfTitle => 'So sánh với chính mình';

  @override
  String get analyzeSelfBody => 'So sánh video mới với video trước đó của bạn.';

  @override
  String get soonBadge => 'Sắp có';

  @override
  String get soonBody =>
      'Chế độ này chưa khả dụng. ARTY chưa thể phân tích theo cách này.';

  @override
  String get trainingEmptyTitle => 'Bắt đầu tập luyện';

  @override
  String get trainingEmptyBody =>
      'Phân tích kỹ thuật để tìm ra điểm cần cải thiện.';

  @override
  String get trainingCurrent => 'Buổi tập hiện tại';

  @override
  String get trainingContinue => 'Tiếp tục tập';

  @override
  String get trainingDrills => 'Bài tập gợi ý';

  @override
  String get trainingHistory => 'Buổi tập gần đây';

  @override
  String trainingDrillsDone(int done, int total) {
    return 'Đã xong $done/$total bài';
  }

  @override
  String trainingMinutes(int minutes) {
    return '$minutes phút';
  }

  @override
  String get trainingDone => 'Đã xong';

  @override
  String get trainingNotStarted => 'Chưa bắt đầu';

  @override
  String get trainingPreviewOnly =>
      'Tính năng tập luyện chưa khả dụng. Đây là dữ liệu mẫu.';

  @override
  String get progressEmptyTitle => 'Chưa có tiến độ';

  @override
  String get progressEmptyBody =>
      'Điểm số và lịch sử sẽ xuất hiện sau lần phân tích thật đầu tiên. Trước đó không hiển thị số liệu nào.';

  @override
  String get progressBreakdown => 'Theo từng kỹ năng';

  @override
  String get progressHistory => 'Lịch sử phân tích';

  @override
  String get progressPassing => 'Chuyền bóng';

  @override
  String get progressFirstTouch => 'Khống chế bước một';

  @override
  String get progressFourWeeksAgo => '4 tuần trước';

  @override
  String get progressTwoWeeksAgo => '2 tuần trước';

  @override
  String get progressNow => 'Hiện tại';

  @override
  String progressChartLabel(int first, int last) {
    return 'Điểm kỹ năng trong 4 tuần qua, từ $first đến $last trên 100.';
  }

  @override
  String get profileGuestName => 'Hồ sơ cầu thủ';

  @override
  String get profileGuestBody => 'Tài khoản chưa khả dụng.';

  @override
  String get profileGroupPlayer => 'Cầu thủ';

  @override
  String get profileEdit => 'Chỉnh sửa hồ sơ';

  @override
  String get profilePosition => 'Vị trí thi đấu';

  @override
  String get profileFoot => 'Chân thuận';

  @override
  String get profileFavourite => 'Cầu thủ yêu thích';

  @override
  String get profileGoals => 'Mục tiêu tập luyện';

  @override
  String get profileGroupPreferences => 'Tùy chọn';

  @override
  String get profileLanguage => 'Ngôn ngữ';

  @override
  String get profileLanguageName => 'Tiếng Việt';

  @override
  String get profileLanguageInfo =>
      'ARTY dùng ngôn ngữ của điện thoại: tiếng Anh hoặc tiếng Việt.';

  @override
  String get profileAppearance => 'Giao diện';

  @override
  String get profileAppearanceValue => 'Theo điện thoại';

  @override
  String get profileAppearanceInfo =>
      'ARTY theo chế độ sáng hoặc tối của điện thoại. Trang chủ và thanh dưới luôn tối.';

  @override
  String get profileGroupAccount => 'Tài khoản';

  @override
  String get profileAccountSettings => 'Cài đặt tài khoản';

  @override
  String get profilePrivacy => 'Quyền riêng tư';

  @override
  String get profilePrivacyInfo =>
      'Video bạn chọn chỉ nằm trên thiết bị này. Bản này không tải gì lên và chưa có tài khoản.';

  @override
  String get profileSubscription => 'Gói đăng ký';

  @override
  String get profileGroupSupport => 'Hỗ trợ';

  @override
  String get profileHelp => 'Trợ giúp';

  @override
  String get profileAbout => 'Giới thiệu ARTY';

  @override
  String get profileAboutBody =>
      'ARTY là huấn luyện viên kỹ năng bóng đá đang được phát triển. Ứng dụng chưa chấm điểm hay phân tích video.';
}
