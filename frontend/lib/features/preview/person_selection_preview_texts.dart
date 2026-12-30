import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Proposed copy of the person selection screens, English and Vietnamese, word for word from
/// tests/evidence/SPEC-003/ui/prompt17-person-screens.md. The names of people and videos are the
/// ones the page and the app already use.
///
/// It lives in the preview, not in the ARB files, so that none of it reaches a release build.
PersonSelectionTexts previewPersonSelectionTexts(Locale locale) {
  final vi = locale.languageCode == 'vi';
  String t(String en, String viText) => vi ? viText : en;
  String video(VideoRole role) => role == VideoRole.personal
      ? t('Your video', 'Video của bạn')
      : t('Reference video', 'Video tham chiếu');
  return PersonSelectionTexts(
    localeName: vi ? 'vi' : 'en',
    videoName: video,
    chooseTitle: (role) => role == VideoRole.personal
        ? t('Tap yourself in the video', 'Chạm vào bạn trong video')
        : t('Tap the player to compare with', 'Chạm vào cầu thủ cần so sánh'),
    chosenHint: t(
      'ARTY will follow this person. Not right? Tap someone else.',
      'ARTY sẽ theo người này. Không đúng? Chạm vào người khác.',
    ),
    nobodyHint: t(
      'No one found here. Tap the body, or move to a clearer moment.',
      'Chưa thấy ai ở đây. Thử chạm vào thân người, hoặc kéo sang lúc nhìn rõ hơn.',
    ),
    follow: t('Follow this person', 'Theo người này'),
    chosenLabel: (role) =>
        role == VideoRole.personal ? t('You', 'Bạn') : t('Idol', 'Thần tượng'),
    personName: (number) => t('Person $number', 'Người $number'),
    moment: t('Moment in the video', 'Thời điểm trong video'),
    seconds: (number) => t('$number s', '$number giây'),
    previousFrame: t('Back one frame', 'Lùi một khung'),
    nextFrame: t('Forward one frame', 'Tiến một khung'),
    contactTitle: t('When the foot meets the ball', 'Lúc chân chạm bóng'),
    thisMoment: t('This moment', 'Đúng lúc này'),
    cantTell: t("I can't tell", 'Không thấy rõ'),
    cantTellNote: t(
      "ARTY won't split this kick into phases.",
      'ARTY sẽ không chia cú đá thành từng giai đoạn cho video này.',
    ),
    carryOn: t('Continue', 'Tiếp tục'),
    pickAgain: t('Pick the moment again', 'Chọn lại lúc chạm bóng'),
    measuringTitle: t('Measuring the movement', 'Đang đo chuyển động'),
    staysOnPhone: t(
      'Your video stays on this phone',
      'Video ở lại trên điện thoại của bạn',
    ),
    cancel: t('Cancel', 'Hủy'),
    lostTitle: (role, number) => role == VideoRole.personal
        ? t(
            'ARTY lost track of you at $number s',
            'ARTY không chắc đâu là bạn từ giây $number',
          )
        : t(
            'ARTY lost track of the player at $number s',
            'ARTY không chắc đâu là cầu thủ cần so sánh từ giây $number',
          ),
    lostAlike: (role) => role == VideoRole.personal
        ? t(
            'Someone dressed like you passed by.',
            'Có người mặc giống bạn đi ngang qua.',
          )
        : t(
            'Someone dressed like this player passed by.',
            'Có người mặc giống cầu thủ này đi ngang qua.',
          ),
    lostHidden: (role) => role == VideoRole.personal
        ? t(
            'You were hidden or out of the picture.',
            'Bạn bị che khuất hoặc ra khỏi hình.',
          )
        : t(
            'This player was hidden or out of the picture.',
            'Cầu thủ này bị che khuất hoặc ra khỏi hình.',
          ),
    chooseAgain: t('Choose again', 'Chọn lại'),
    useMeasured: t('Use what was measured', 'Chỉ dùng đoạn đã đo'),
    unreadableHdr: t(
      "This video was recorded in HDR, which ARTY can't read yet. Turn HDR off in the camera "
          'and record again, or choose another video.',
      'Video này quay ở chế độ HDR nên ARTY chưa đọc được. Hãy tắt HDR trong máy ảnh rồi '
          'quay lại, hoặc chọn video khác.',
    ),
    unreadableOther: t(
      "ARTY can't read this video. Please choose another one.",
      'ARTY không đọc được video này. Hãy chọn video khác.',
    ),
    replaceVideo: t('Replace video', 'Thay video'),
  );
}
