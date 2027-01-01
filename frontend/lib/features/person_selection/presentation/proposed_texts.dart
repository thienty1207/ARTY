import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/domain/person_selection.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/video_input/domain/video_input_limits.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// Proposed copy of the person selection screens, English and Vietnamese, word for word from
/// tests/evidence/SPEC-003/ui/prompt17-person-screens.md and, for what changed afterwards,
/// prompt18-person-screens.md beside it. The names of people and videos are the
/// ones the page and the app already use.
///
/// It lives here, not in the ARB files, because it is not approved. Only the preview and the
/// flow of the trial ask for it, and neither exists in a release build.
PersonSelectionTexts proposedPersonSelectionTexts(Locale locale) {
  final vi = locale.languageCode == 'vi';
  String t(String en, String viText) => vi ? viText : en;
  String video(VideoRole role) => role == VideoRole.personal
      ? t('Your video', 'Video của bạn')
      : t('Reference video', 'Video tham chiếu');
  const limits = VideoInputLimits.defaults;
  final seconds = limits.maxDurationMs ~/ 1000;
  final bestFrom = limits.recommendedMinDurationMs ~/ 1000;
  final bestTo = limits.recommendedMaxDurationMs ~/ 1000;
  final megabytes = limits.maxSizeBytes ~/ 1000000;
  // Where the app's choosing step already refuses for the same cause, its words are kept.
  String unreadable(UnreadableReason reason) => switch (reason) {
    UnreadableReason.hdr => t(
      "This video was recorded in HDR, which ARTY can't read yet. Turn HDR off in the camera "
          'and record again, or choose another video.',
      'Video này quay ở chế độ HDR nên ARTY chưa đọc được. Hãy tắt HDR trong máy ảnh rồi '
          'quay lại, hoặc chọn video khác.',
    ),
    UnreadableReason.tenBit => t(
      "This video holds more shades of colour than a normal video, and ARTY can't read that "
          "yet. Record again with your camera's standard video settings, or choose another video.",
      'Video này lưu nhiều sắc độ màu hơn video thường nên ARTY chưa đọc được. Hãy quay lại '
          'bằng cài đặt video tiêu chuẩn của máy ảnh, hoặc chọn video khác.',
    ),
    UnreadableReason.colours => t(
      "ARTY can't read the way this video stores its colours yet. Record again with your "
          "camera's standard video settings, or choose another video.",
      'ARTY chưa đọc được cách video này lưu màu. Hãy quay lại bằng cài đặt video tiêu chuẩn '
          'của máy ảnh, hoặc chọn video khác.',
    ),
    UnreadableReason.format => t(
      "ARTY can't read this video's format on this phone. Record again with your camera's "
          'standard video settings, or choose another video.',
      'Trên điện thoại này, ARTY không đọc được định dạng của video. Hãy quay lại bằng cài '
          'đặt video tiêu chuẩn của máy ảnh, hoặc chọn video khác.',
    ),
    UnreadableReason.damaged => t(
      "ARTY couldn't finish reading this video. The file may be damaged. Try again, or choose "
          'another video.',
      'ARTY không đọc hết được video này. Có thể tệp bị hỏng. Hãy thử lại hoặc chọn video khác.',
    ),
    UnreadableReason.cutOff => t(
      'This video file is incomplete: its end is missing. Copy or download it again, or choose '
          'another video.',
      'Tệp video này chưa đầy đủ, bị thiếu đoạn cuối. Hãy sao chép hoặc tải lại, hoặc chọn '
          'video khác.',
    ),
    UnreadableReason.decoderBusy => t(
      "The phone couldn't start reading this video. Close other apps that play or record video "
          'and try again, or choose another video.',
      'Điện thoại chưa bắt đầu đọc được video này. Hãy đóng các ứng dụng đang phát hoặc quay '
          'video rồi thử lại, hoặc chọn video khác.',
    ),
    UnreadableReason.tooSlow => t(
      'Reading the video took too long. Try again, or choose a shorter clip.',
      'Đọc video mất quá nhiều thời gian. Hãy thử lại hoặc chọn clip ngắn hơn.',
    ),
    UnreadableReason.fileGone => t(
      "ARTY can't find this video file any more. Choose the video again.",
      'ARTY không còn thấy tệp video này. Hãy chọn lại video.',
    ),
    UnreadableReason.noPermission => t(
      'ARTY cannot access this file. Choose it again from the picker.',
      'ARTY không truy cập được tệp này. Hãy chọn lại từ trình chọn video.',
    ),
    UnreadableReason.pictureShape => t(
      "ARTY can't read how the picture in this video is shaped or turned yet. Choose another "
          'video, or record again with the camera app.',
      'ARTY chưa đọc được kiểu khung hình hoặc chiều xoay của video này. Hãy chọn video khác, '
          'hoặc quay lại bằng ứng dụng máy ảnh.',
    ),
    UnreadableReason.tooLarge => t(
      'This video is larger than $megabytes MB. Choose a shorter or lower-quality recording.',
      'Video lớn hơn $megabytes MB. Hãy chọn bản quay ngắn hơn hoặc chất lượng thấp hơn.',
    ),
    UnreadableReason.tooLong => t(
      'This video is longer than $seconds seconds. Trim it to $seconds seconds or less, '
          'ideally $bestFrom–$bestTo seconds.',
      'Video dài hơn $seconds giây. Hãy cắt còn tối đa $seconds giây, tốt nhất '
          '$bestFrom–$bestTo giây.',
    ),
    UnreadableReason.badLength => t(
      'This video has no valid length. Choose a different video.',
      'Video này không có độ dài hợp lệ. Hãy chọn video khác.',
    ),
    UnreadableReason.notAVideo => t(
      'This file is not a video ARTY can read. Choose an MP4 or MOV recorded on your phone.',
      'Tệp này không phải video mà ARTY đọc được. Hãy chọn video MP4 hoặc MOV quay bằng '
          'điện thoại.',
    ),
    UnreadableReason.noFrames => t(
      'ARTY found no picture it can use in this video. Choose another video.',
      'ARTY không tìm được khung hình nào dùng được trong video này. Hãy chọn video khác.',
    ),
    UnreadableReason.appFault => t(
      'Something went wrong in ARTY. The problem is not your video. Try again.',
      'ARTY vừa gặp lỗi. Lỗi không phải do video của bạn. Hãy thử lại.',
    ),
    UnreadableReason.nobodyFound => t(
      "ARTY couldn't find anyone in this video. Choose one where the whole body is clear to "
          'see.',
      'ARTY không tìm thấy người nào trong video này. Hãy chọn video thấy rõ toàn thân.',
    ),
    UnreadableReason.lowQuality => t(
      "The picture isn't clear enough to measure the movement. Record again in good light with "
          'the whole body in view, or choose another video.',
      'Hình chưa đủ rõ để đo chuyển động. Hãy quay lại ở nơi đủ sáng, thấy rõ toàn thân, '
          'hoặc chọn video khác.',
    ),
    UnreadableReason.other => t(
      "ARTY can't read this video. Please choose another one.",
      'ARTY không đọc được video này. Hãy chọn video khác.',
    ),
  };
  String missing(MissingReason reason) => switch (reason) {
    MissingReason.notMarked => t(
      'Ball contact was not marked.',
      'Chưa đánh dấu lúc chạm bóng.',
    ),
    MissingReason.noFrameAtMoment => t(
      'There is no frame at the marked moment.',
      'Không có khung hình nào đúng lúc đã đánh dấu.',
    ),
    MissingReason.bodyNotSeen => t(
      'The body parts needed could not be seen clearly.',
      'Không thấy rõ các phần cơ thể cần đo.',
    ),
    MissingReason.legUnknown => t(
      'The kicking leg is not known.',
      'Chưa biết chân nào đá.',
    ),
    MissingReason.legsAlike => t(
      'Both legs moved much the same.',
      'Hai chân chuyển động gần như nhau.',
    ),
    MissingReason.legsNotSeen => t(
      'Around the marked moment both legs were not seen long enough, or the video starts too close to it.',
      'Quanh lúc đánh dấu không thấy đủ cả hai chân, hoặc video bắt đầu quá sát lúc đó.',
    ),
    MissingReason.noKickSeen => t(
      'No movement could clearly be seen as a kick.',
      'Không thấy rõ chuyển động nào giống cú đá.',
    ),
    MissingReason.markDoesNotFit => t(
      'The marked moment does not fit the movement.',
      'Lúc đã đánh dấu không khớp với chuyển động.',
    ),
    MissingReason.severalKicks => t(
      'Several fast movements look alike, so it is not known which one is the kick.',
      'Có nhiều đoạn chuyển động nhanh giống nhau, nên không biết đoạn nào là cú đá.',
    ),
    MissingReason.movementNotSeen => t(
      'This movement was not seen.',
      'Không thấy động tác này.',
    ),
    MissingReason.severalPeople => t(
      'More than one person was read.',
      'Đọc được nhiều hơn một người.',
    ),
    MissingReason.nobodySeen => t('No person was seen.', 'Không thấy người.'),
    MissingReason.noFrameTimes => t(
      'The video gives no usable times for its frames.',
      'Video không cho biết thời điểm của các khung hình.',
    ),
    MissingReason.tooLittleSeen => t(
      'The person was seen in too few frames.',
      'Người này hiện trong quá ít khung hình.',
    ),
    MissingReason.notSteady => t(
      'The reading was not steady enough.',
      'Số đọc chưa đủ ổn định.',
    ),
    MissingReason.other => t(
      'ARTY could not work this out.',
      'ARTY không tính được.',
    ),
  };

  return PersonSelectionTexts(
    trialEntryAction: t(
      'Try measuring (trial)',
      'Thử đo chuyển động (bản thử)',
    ),
    trialEntryNote: t(
      'This is a trial. ARTY finds the points of the body in both videos on '
          'this phone. Nothing is sent. ARTY forgets them when you leave the '
          'videos.',
      'Đây là bản thử. ARTY tìm các điểm trên cơ thể trong cả hai video ngay '
          'trên điện thoại này. Không có gì được gửi đi. ARTY quên các điểm '
          'này khi bạn rời phần video.',
    ),
    trialReadyBody: t(
      'Both clips are checked and prepared on this phone. Nothing was '
          'uploaded.',
      'Cả hai clip đã được kiểm tra và chuẩn bị trên điện thoại này. Không có '
          'gì được tải lên.',
    ),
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
    confirmOneTitle: (role) => role == VideoRole.personal
        ? t('Is this you?', 'Đây là bạn phải không?')
        : t(
            'Is this the player to compare with?',
            'Đây là cầu thủ cần so sánh phải không?',
          ),
    confirmOneHint: t(
      'Not this person? Move to another moment.',
      'Không phải người này? Kéo sang lúc khác.',
    ),
    followOne: t('Yes, follow this person', 'Đúng, theo người này'),
    chosenLabel: (role) =>
        role == VideoRole.personal ? t('You', 'Bạn') : t('Idol', 'Thần tượng'),
    personName: (number) => t('Person $number', 'Người $number'),
    moment: t('Moment in the video', 'Thời điểm trong video'),
    seconds: (number) => t('$number s', '$number giây'),
    previousFrame: t('Back one frame', 'Lùi một khung'),
    nextFrame: t('Forward one frame', 'Tiến một khung'),
    contactTitle: t('When the foot meets the ball', 'Lúc chân chạm bóng'),
    contactRelies: t(
      'ARTY relies on this mark. It only checks that the movement around it looks like a kick: a '
          'wrong moment gives wrong angles and phases.',
      'ARTY dựa vào mốc này. ARTY chỉ kiểm tra được chuyển động quanh đó có giống cú đá hay '
          'không: chọn sai lúc thì góc và các giai đoạn cũng sai.',
    ),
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
    measuringWaiting: t('Waiting its turn', 'Đang chờ tới lượt'),
    measuringFollowing: t(
      'Following the chosen person',
      'Đang theo người đã chọn',
    ),
    measuringFrames: (done, total) =>
        t('$done / $total frames', '$done / $total khung hình'),
    measuringAngles: t('Working out the angles', 'Đang tính các góc'),
    measuringDone: t('Done', 'Đã xong'),
    measuringStopped: t('Stopped', 'Đã dừng'),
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
    measuredPart: (measured, total) => t(
      '$measured of $total seconds measured',
      'Đã đo $measured trên $total giây',
    ),
    nobodyTitle: (number) => t(
      'No one to follow at $number s',
      'Không thấy rõ người ở giây $number',
    ),
    nobodyAdvice: t(
      'Choose again at a moment where the whole body is clear and no one stands close.',
      'Hãy chọn lại ở lúc thấy rõ toàn thân và không có ai đứng sát bên.',
    ),
    stoppedTitle: t('Measuring stopped', 'Đã dừng đo'),
    stoppedText: t(
      'You left the app, so ARTY stopped. Your choices are still here.',
      'Bạn đã rời ứng dụng nên ARTY dừng đo. Các lựa chọn của bạn vẫn còn.',
    ),
    measureAgain: t('Measure again', 'Đo lại'),
    unreadableTitle: (reason) => switch (reason) {
      UnreadableReason.nobodyFound => t(
        'No one found in this video',
        'Không thấy ai trong video này',
      ),
      UnreadableReason.lowQuality => t(
        "The picture isn't clear enough",
        'Hình chưa đủ rõ',
      ),
      UnreadableReason.appFault => t('ARTY ran into a problem', 'ARTY gặp lỗi'),
      _ => t("This video can't be used", 'Video này chưa dùng được'),
    },
    unreadableText: unreadable,
    replaceVideo: t('Replace video', 'Thay video'),
    retry: t('Try again', 'Thử lại'),
    opening: t('Opening the video…', 'Đang mở video…'),
    frameFailed: t(
      "That moment couldn't be shown. Move to another one.",
      'Không xem được đúng lúc đó. Hãy kéo sang lúc khác.',
    ),
    resultTitle: t('What was measured', 'Kết quả đo'),
    resultTrial: t('Trial result', 'Bản thử nghiệm'),
    resultAccuracy: t(
      'The knee and hip angles are not accurate enough yet to judge a movement by. All angles are read from the picture, so only a view from the side reads like the angle of the joint.',
      'Góc gối và góc hông chưa đủ chính xác để đánh giá động tác. Mọi góc đều đọc trên ảnh, nên chỉ khi quay từ bên cạnh mới gần với góc của khớp.',
    ),
    partlyMeasured: t(
      'Only part of the video was measured.',
      'Chỉ đo được một phần video.',
    ),
    notMeasured: t('This video was not measured.', 'Video này chưa được đo.'),
    lengthUnknown: t(
      'How much of the video was measured is not known.',
      'Không rõ đã đo được bao nhiêu video.',
    ),
    framesWithPerson: (found, all, percent) => t(
      'Person seen in $percent% of frames ($found of $all)',
      'Thấy người trong $percent% số khung hình ($found/$all)',
    ),
    framesUnknown: t(
      'How often the person was seen is not known.',
      'Không rõ người này hiện trong bao nhiêu khung hình.',
    ),
    contactAt: (time) => t(
      'You marked ball contact at $time',
      'Bạn đánh dấu lúc chạm bóng ở $time',
    ),
    contactSupported: t(
      'The movement around this moment looks like a kick. ARTY does not see the ball.',
      'Chuyển động quanh lúc này giống một cú đá. ARTY không nhận ra quả bóng.',
    ),
    contactNotMarked: t(
      'Ball contact was not marked.',
      'Chưa đánh dấu lúc chạm bóng.',
    ),
    kickingLeg: (side) => switch (side) {
      BodySide.left => t('Kicking leg: left', 'Chân đá: trái'),
      BodySide.right => t('Kicking leg: right', 'Chân đá: phải'),
    },
    kickingLegUnknown: t('Kicking leg: not known', 'Chân đá: chưa xác định'),
    otherFootThanNamed: (kicked) => switch (kicked) {
      BodySide.left => t(
        'You chose right as your dominant foot. In this video ARTY sees the left leg kicking.',
        'Bạn đã chọn chân thuận là chân phải. Trong video này, ARTY thấy chân đá là chân trái.',
      ),
      BodySide.right => t(
        'You chose left as your dominant foot. In this video ARTY sees the right leg kicking.',
        'Bạn đã chọn chân thuận là chân trái. Trong video này, ARTY thấy chân đá là chân phải.',
      ),
    },
    // tests/evidence/SPEC-003/phases/prompt19-mark-error.json: 30 and 60 pictures a second.
    kneeDependsOnMark: t(
      'The leg moves very fast here. A mark one frame off can change the angle of the kicking '
          'knee by tens of degrees.',
      'Lúc này chân vung rất nhanh. Chỉ cần đánh dấu lệch một khung hình, góc gối chân đá có '
          'thể đổi tới vài chục độ.',
    ),
    anglesAtContact: t(
      'Angles at the frame you marked',
      'Góc tại khung hình bạn đánh dấu',
    ),
    kneeName: t('Knee of the kicking leg', 'Gối chân đá'),
    hipName: t('Hip of the kicking leg', 'Hông chân đá'),
    trunkName: t('Trunk lean', 'Độ nghiêng thân'),
    degrees: (degrees) => '$degrees°',
    trunkLean: (degrees) => switch (degrees) {
      0 => t('0°, upright in the picture', '0°, thẳng đứng trên ảnh'),
      < 0 => t(
        '${-degrees}° to the left in the picture',
        'Nghiêng ${-degrees}° sang trái ảnh',
      ),
      _ => t(
        '$degrees° to the right in the picture',
        'Nghiêng $degrees° sang phải ảnh',
      ),
    },
    trunkLeanSpoken: (degrees) => switch (degrees) {
      0 => t('0 degrees, upright in the picture', '0 độ, thẳng đứng trên ảnh'),
      < 0 => t(
        '${-degrees} degrees to the left in the picture',
        'Nghiêng ${-degrees} độ sang trái ảnh',
      ),
      _ => t(
        '$degrees degrees to the right in the picture',
        'Nghiêng $degrees độ sang phải ảnh',
      ),
    },
    degreesSpoken: (degrees) => t('$degrees degrees', '$degrees độ'),
    notMeasuredBecause: (reason) => t(
      'Not measured. ${missing(reason)}',
      'Không đo được. ${missing(reason)}',
    ),
    phasesTitle: t('Phases of the kick', 'Các giai đoạn của cú đá'),
    phaseName: (phase) => switch (phase) {
      TrialPhaseName.approach => t('Run-up', 'Chạy đà'),
      TrialPhaseName.preparation => t('Preparation', 'Chuẩn bị'),
      TrialPhaseName.swing => t('Swing', 'Vung chân'),
      TrialPhaseName.followThrough => t('Follow-through', 'Kết thúc'),
    },
    fromTo: (from, to) => t('$from to $to', '$from đến $to'),
    notFoundBecause: (reason) => t(
      'Not found. ${missing(reason)}',
      'Không tìm được. ${missing(reason)}',
    ),
    missingReason: missing,
    markMayBeWrong: t(
      'No kick could be made out at the marked moment. The mark may be wrong.',
      'Không nhận ra được cú đá tại lúc bạn đánh dấu. Có thể lúc đánh dấu chưa đúng.',
    ),
    details: t('Details', 'Chi tiết'),
    licences: t('Licences', 'Giấy phép'),
    poseModel: (model) => t('Pose model: $model', 'Mô hình dáng người: $model'),
    poseRuntime: (runtime) => t('Engine: $runtime', 'Bộ máy chạy: $runtime'),
    methodUsed: (name, version) =>
        t('Method: $name $version', 'Cách đo: $name $version'),
    done: t('Done', 'Xong'),
  );
}
