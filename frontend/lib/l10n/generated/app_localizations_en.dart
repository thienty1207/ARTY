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
  String get homeNewAnalysis => 'Analyze technique';

  @override
  String get homeScore => 'Skill score';

  @override
  String get homeTrend => 'in 4 weeks';

  @override
  String get homeRecent => 'Recent analysis';

  @override
  String get homePause => 'Pause promotions';

  @override
  String get homeResume => 'Resume promotions';

  @override
  String get homeAll => 'See all';

  @override
  String get homeHistory => 'All analyses';

  @override
  String get homeToday => 'Today';

  @override
  String get homeYesterday => 'Yesterday';

  @override
  String get homeShooting => 'Shooting';

  @override
  String get homeDribbling => 'Dribbling';

  @override
  String get homeTab => 'Home';

  @override
  String get homeAnalyze => 'Analyze';

  @override
  String get homeTraining => 'Training';

  @override
  String get homeProgress => 'Progress';

  @override
  String get homeProfile => 'Profile';

  @override
  String get homeAlerts => 'Notifications';

  @override
  String get homeNoAlerts => 'No notifications yet.';

  @override
  String get homeNotAvailable => 'This section is not available yet.';

  @override
  String get homeSponsored => 'Sponsored';

  @override
  String get homeShop => 'Shop now';

  @override
  String get homeDiscover => 'Learn more';

  @override
  String get homeDemo => 'Sample data for preview only.';

  @override
  String get homeNoScore => 'No score yet';

  @override
  String get homeFailed => 'Couldn’t load your overview.';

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

  @override
  String get viTitle => 'New analysis';

  @override
  String get viSkillLabel => 'Skill';

  @override
  String get viSkillShooting => 'Basic shooting';

  @override
  String get viFootLabel => 'Dominant foot';

  @override
  String get viFootLeft => 'Left';

  @override
  String get viFootRight => 'Right';

  @override
  String get viYourVideo => 'Your video';

  @override
  String get viReferenceVideo => 'Reference video';

  @override
  String get viYourVideoHint => 'A clip of you doing the skill.';

  @override
  String get viReferenceHint =>
      'A clip of the technique you want to compare with. Only use a clip you have the right to use.';

  @override
  String get viChoose => 'Choose video';

  @override
  String get viReplace => 'Replace';

  @override
  String get viRemove => 'Remove';

  @override
  String get viPreview => 'Preview';

  @override
  String get viDismiss => 'Dismiss';

  @override
  String get viPicking => 'Waiting for the picker…';

  @override
  String get viReading => 'Checking the video…';

  @override
  String get viMeasuring => 'Checking brightness…';

  @override
  String viDurationSeconds(String seconds) {
    return '$seconds s';
  }

  @override
  String viSizeMegabytes(String megabytes) {
    return '$megabytes MB';
  }

  @override
  String get viPortrait => 'portrait';

  @override
  String get viLandscape => 'landscape';

  @override
  String get viStatusChecked => 'All 3 questions answered';

  @override
  String get viStatusRejected => 'Can\'t be used';

  @override
  String get viStatusNeedsAnswers => 'Needs your answers';

  @override
  String get viStatusSuggestions => 'Ready with suggestions';

  @override
  String get viStatusActionRequired => 'Action required';

  @override
  String get viStatusProcessing => 'Processing';

  @override
  String get viStatusReadyClip => 'Ready';

  @override
  String viThumbnailLabel(String clip, String duration) {
    return '$clip: thumbnail, $duration';
  }

  @override
  String get viRejEmptyFile => 'The file is empty. Choose a different video.';

  @override
  String get viRejNotAVideo =>
      'This file is not a video ARTY can read. Choose an MP4 or MOV recorded on your phone.';

  @override
  String get viRejUnreadable =>
      'This video could not be opened. It may be damaged or use a format this phone cannot play. Try another video.';

  @override
  String get viRejCorruptFile =>
      'The video file looks damaged or incomplete. Copy it again or choose another one.';

  @override
  String get viRejAccessDenied =>
      'ARTY cannot access this file. Choose it again from the picker.';

  @override
  String get viRejTimedOut =>
      'Reading the video took too long. Try again, or choose a shorter clip.';

  @override
  String get viRejNoVideoTrack =>
      'This file has sound but no picture. Choose a video.';

  @override
  String get viRejDurationUnreadable =>
      'The length of this video cannot be read. Choose a different video.';

  @override
  String get viRejDurationInvalid =>
      'This video has no valid length. Choose a different video.';

  @override
  String viRejDurationExceeded(
    int limitSeconds,
    int minSeconds,
    int maxSeconds,
  ) {
    return 'This video is longer than $limitSeconds seconds. Trim it to $limitSeconds seconds or less, ideally $minSeconds–$maxSeconds seconds.';
  }

  @override
  String viRejSizeExceeded(int limitMegabytes) {
    return 'This video is larger than $limitMegabytes MB. Choose a shorter or lower-quality recording.';
  }

  @override
  String get viRejDimensionsUnreadable =>
      'The picture size of this video cannot be read. Choose a different video.';

  @override
  String get viRejContainerUnsupported =>
      'ARTY accepts MP4 and MOV videos only. Choose one of those.';

  @override
  String get viRejCodecUnsupported =>
      'This phone cannot play this video format. Record again in a standard format (H.264 or HEVC) or choose another video.';

  @override
  String get viRejMetadataInvalid =>
      'ARTY got details about this video that cannot be right, so it cannot be used. Choose a different video.';

  @override
  String viFlagShorter(int minSeconds) {
    return 'Shorter than $minSeconds seconds: a very short clip gives less to compare.';
  }

  @override
  String viFlagLonger(int maxSeconds) {
    return 'Longer than $maxSeconds seconds: a clip of a single attempt compares better.';
  }

  @override
  String viFlagDecodeUnknown(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other:
          'ARTY could not confirm that this phone can play the video format.',
      two: 'ARTY could not confirm that this phone can play the format of these videos.',
    );
    return '$_temp0';
  }

  @override
  String viFlagLowLightMeasured(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'The picture looks dark.',
      two: 'Both pictures look dark.',
    );
    return '$_temp0 Film in better light if you can.';
  }

  @override
  String get viFlagLowLightReported =>
      'You said the light is not good enough. Film in better light if you can.';

  @override
  String viFlagNotFullBody(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'You said the whole body is not visible. Choose or film a clip that shows head to feet for the whole movement.',
      two: 'You said the whole body is not visible in both videos. Choose or film clips that show head to feet for the whole movement.',
    );
    return '$_temp0';
  }

  @override
  String viFlagFullBodyUnsure(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'You are not sure the whole body is visible. Watch the clip again, or choose one that shows head to feet.',
      two: 'You are not sure the whole body is visible in both videos. Watch them again, or choose clips that show head to feet.',
    );
    return '$_temp0';
  }

  @override
  String viFlagNotSinglePerson(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'You said more than one person is in the clip. Use a clip with only you or only the person you want to compare.',
      two: 'You said both clips have more than one person. Use clips with only you or only the person you want to compare.',
    );
    return '$_temp0';
  }

  @override
  String viFlagSinglePersonUnsure(int clips) {
    String _temp0 = intl.Intl.pluralLogic(
      clips,
      locale: localeName,
      other: 'You are not sure only one person is in the clip. Watch it again, or choose another.',
      two: 'You are not sure both clips show only one person. Watch them again, or choose others.',
    );
    return '$_temp0';
  }

  @override
  String get viFlagAngleMismatch =>
      'You said the two clips were filmed from different angles. Comparison works best when both are filmed from a similar angle, for example both from the side.';

  @override
  String get viFlagAngleUnsure =>
      'You are not sure the two angles are similar. Comparison works best from a similar angle.';

  @override
  String get viSourceMeasured => 'Measured';

  @override
  String get viSourceReported => 'You reported';

  @override
  String get viSourceUnknown => 'Unknown';

  @override
  String get viScopeBoth => 'Both videos';

  @override
  String get viScopeSession => 'The two videos compared';

  @override
  String get viQSinglePerson => 'Is only one person in the clip?';

  @override
  String get viQFullBody =>
      'Is the whole body visible, head to feet, during the whole movement, with nothing blocking it?';

  @override
  String get viQLighting => 'Is there enough light to see the body clearly?';

  @override
  String get viQAngle => 'Were both clips filmed from a similar angle?';

  @override
  String get viYes => 'Yes';

  @override
  String get viNo => 'No';

  @override
  String get viUnsure => 'Not sure';

  @override
  String get viRightsHeadlinePersonal => 'Use your own video';

  @override
  String get viRightsHeadlineReference => 'Use a reference video';

  @override
  String get viRightsCheckboxPersonal =>
      'I appear in this video, or the people in it allowed me to use it, and I may use it in ARTY.';

  @override
  String get viRightsCheckboxReference =>
      'I have the right to use this reference video for my own training analysis.';

  @override
  String get viRightsNote =>
      'The video stays on this phone. Nothing is uploaded.';

  @override
  String get viRightsContinue => 'Continue';

  @override
  String get viRightsCancel => 'Cancel';

  @override
  String get viRightsConfirmed => 'Rights confirmed';

  @override
  String get viRightsMissing => 'Rights not confirmed';

  @override
  String get viRightsConfirmAction => 'Confirm rights';

  @override
  String get viConsentTitle => 'Analysis on this phone';

  @override
  String get viConsentBody =>
      'Allow ARTY to analyse these two clips on this phone, for example to measure how bright they are. Nothing is uploaded or sent to anyone. You can withdraw this at any time, and you are asked again if you change a video.';

  @override
  String get viConsentCheckbox =>
      'I allow ARTY to analyse my clips on this phone.';

  @override
  String get viPrepare => 'Prepare for analysis';

  @override
  String get viBlockersTitle => 'Still needed';

  @override
  String viBlockerClipMissing(Object clip) {
    return '$clip: choose a video.';
  }

  @override
  String viBlockerClipRejected(Object clip) {
    return '$clip: this video can\'t be used. Replace it.';
  }

  @override
  String viBlockerRights(Object clip) {
    return '$clip: confirm you have the right to use it.';
  }

  @override
  String viBlockerAnswers(Object clip) {
    return '$clip: answer the questions.';
  }

  @override
  String viBlockerSinglePerson(Object clip) {
    return '$clip: it must show exactly one person.';
  }

  @override
  String viBlockerFullBody(Object clip) {
    return '$clip: it must show the whole body, head to feet. Choose or film another clip.';
  }

  @override
  String get viBlockerConsent => 'Allow analysis on this phone.';

  @override
  String get viBlockerFoot => 'Choose your dominant foot.';

  @override
  String get viBlockerAngle => 'Say whether both clips have a similar angle.';

  @override
  String get viBlockerChecks => 'Wait for the checks to finish.';

  @override
  String get viReadyTitle => 'Videos ready';

  @override
  String get viReadyBody =>
      'Both clips are checked and prepared on this phone. Analysis is not available in this version yet. Nothing was uploaded.';

  @override
  String viPreviewTitle(String clip) {
    return '$clip: preview';
  }

  @override
  String get viPlay => 'Play';

  @override
  String get viPause => 'Pause';

  @override
  String get viClose => 'Close';

  @override
  String get viPreviewError => 'This video could not be played here.';

  @override
  String get viPreviewLoading => 'Opening the video…';

  @override
  String viStepLabel(int current, int total, String name) {
    return 'Step $current of $total: $name';
  }

  @override
  String get viStepAdd => 'Add videos';

  @override
  String get viStepReview => 'Review';

  @override
  String get viStepConfirm => 'Confirm';

  @override
  String get viAddHeading => 'Add your videos';

  @override
  String get viAddSub => 'Compare your technique with a reference clip.';

  @override
  String viLimitsLine(
    int limitSeconds,
    int limitMegabytes,
    int minSeconds,
    int maxSeconds,
  ) {
    return 'Up to $limitSeconds s and $limitMegabytes MB each. $minSeconds–$maxSeconds s works best.';
  }

  @override
  String get viTipsTitle => 'Recording tips';

  @override
  String get viTip1 =>
      'Film from the side with your whole body in view, head to feet.';

  @override
  String get viTip2 => 'Keep the phone steady, about hip height.';

  @override
  String get viTip3 => 'Use good light and have only one person in the shot.';

  @override
  String get viTip4 => 'Film both clips from a similar angle.';

  @override
  String get viContinue => 'Continue';

  @override
  String get viBack => 'Back';

  @override
  String get viAddNeedBoth => 'Add both videos to continue.';

  @override
  String get viAddFixRejected =>
      'Replace the video that can\'t be used to continue.';

  @override
  String get viReviewHeading => 'Review your videos';

  @override
  String get viReviewSub =>
      'Watch each clip, then answer three quick questions. ARTY does not check them yet: your answers are recorded as yours.';

  @override
  String get viAnswerQuestions => 'Answer questions';

  @override
  String get viEditAnswers => 'Edit answers';

  @override
  String get viHideAnswers => 'Hide answers';

  @override
  String viQuestionsProgress(int answered, int total) {
    return '$answered of $total answered';
  }

  @override
  String viQuestionsTitle(String clip) {
    return '$clip: quality questions';
  }

  @override
  String get viReviewNeedAnswers =>
      'Answer the questions for both videos to continue.';

  @override
  String get viConfirmHeading => 'Confirm and prepare';

  @override
  String get viConfirmSub =>
      'Check the summary, then prepare your videos on this phone.';

  @override
  String get viSummaryTitle => 'Selected videos';

  @override
  String get viQualityTitle => 'Quality check';

  @override
  String get viQualityNone => 'No problems found.';

  @override
  String get viFix => 'Fix';

  @override
  String get viRejectedTitle => 'These videos can\'t be compared yet';

  @override
  String get viRejectedBody =>
      'ARTY can\'t use at least one video. Replace it and try again. Nothing was uploaded.';

  @override
  String viRejectedWhich(String videos) {
    return 'To fix: $videos.';
  }

  @override
  String get viReplaceVideo => 'Replace video';

  @override
  String get viEditVideos => 'Edit videos';

  @override
  String get viEdit => 'Edit';

  @override
  String get viFlagLowLightUnsure =>
      'You are not sure the light is good enough. Check that the body is clearly visible, or film in better light.';

  @override
  String viBlockerReplacement(String clip) {
    return '$clip: the new video was not added. Try again or keep the current one.';
  }

  @override
  String viBlockerRole(String clip) {
    return '$clip: say which video this is.';
  }

  @override
  String get viReplaceKeptOld => 'The previous video is still selected.';

  @override
  String get viTryAgain => 'Try again';

  @override
  String get viKeepCurrent => 'Keep current video';

  @override
  String get viFixReplacement =>
      'Try again or keep the current video to continue.';

  @override
  String get viRecoveredText =>
      'ARTY was closed while you were choosing a video, and this one came back. Which video is it?';

  @override
  String get viRecoveredPersonal => 'It\'s my video';

  @override
  String get viRecoveredReference => 'It\'s the reference';

  @override
  String viActionFor(String action, String clip) {
    return '$action: $clip';
  }

  @override
  String viAddNeedOne(String clip) {
    return 'Still missing: $clip.';
  }

  @override
  String get homeEmptyTitle => 'No analyses yet';

  @override
  String get homeEmptyBody =>
      'Your first one will appear here. Nothing is shown until you have real results.';

  @override
  String get analyzeSubtitle => 'Choose your analysis mode';

  @override
  String get analyzeIdolTitle => 'Compare with Idol';

  @override
  String get analyzeIdolBody =>
      'Compare your technique with a reference video.';

  @override
  String get analyzeMineTitle => 'Analyze My Technique';

  @override
  String get analyzeMineBody => 'Feedback from a single video of you.';

  @override
  String get analyzeSelfTitle => 'Compare with Myself';

  @override
  String get analyzeSelfBody =>
      'Compare a new video with an earlier one of yours.';

  @override
  String get soonBadge => 'Coming soon';

  @override
  String get soonBody =>
      'This mode is not available yet. ARTY cannot analyze with it.';

  @override
  String get trainingEmptyTitle => 'Your training starts here';

  @override
  String get trainingEmptyBody =>
      'Analyze your technique to discover what to improve.';

  @override
  String get trainingCurrent => 'Current session';

  @override
  String get trainingContinue => 'Continue training';

  @override
  String get trainingDrills => 'Recommended drills';

  @override
  String get trainingHistory => 'Recent sessions';

  @override
  String trainingDrillsDone(int done, int total) {
    return '$done of $total drills done';
  }

  @override
  String trainingMinutes(int minutes) {
    return '$minutes min';
  }

  @override
  String get trainingDone => 'Done';

  @override
  String get trainingNotStarted => 'Not started';

  @override
  String get trainingPreviewOnly =>
      'Training sessions are not available yet. This is sample data.';

  @override
  String get progressEmptyTitle => 'No progress yet';

  @override
  String get progressEmptyBody =>
      'Your score and history appear after your first real analysis. Nothing is shown before that.';

  @override
  String get progressBreakdown => 'Skill breakdown';

  @override
  String get progressHistory => 'Session history';

  @override
  String get progressPassing => 'Passing';

  @override
  String get progressFirstTouch => 'First touch';

  @override
  String get progressFourWeeksAgo => '4 weeks ago';

  @override
  String get progressTwoWeeksAgo => '2 weeks ago';

  @override
  String get progressNow => 'Now';

  @override
  String progressChartLabel(int first, int last) {
    return 'Skill score over the last 4 weeks, from $first to $last out of 100.';
  }

  @override
  String get profileGuestName => 'Player profile';

  @override
  String get profileGuestBody => 'Accounts are not available yet.';

  @override
  String get profileGroupPlayer => 'Player';

  @override
  String get profileEdit => 'Edit profile';

  @override
  String get profilePosition => 'Playing position';

  @override
  String get profileFoot => 'Dominant foot';

  @override
  String get profileFavourite => 'Favourite player';

  @override
  String get profileGoals => 'Training goals';

  @override
  String get profileGroupPreferences => 'Preferences';

  @override
  String get profileLanguage => 'Language';

  @override
  String get profileLanguageName => 'English';

  @override
  String get profileLanguageInfo =>
      'ARTY follows the language of your phone: English or Vietnamese.';

  @override
  String get profileAppearance => 'Appearance';

  @override
  String get profileAppearanceValue => 'Follows your phone';

  @override
  String get profileAppearanceInfo =>
      'ARTY follows your phone\'s light or dark setting. Home and the bottom bar are always dark.';

  @override
  String get profileGroupAccount => 'Account';

  @override
  String get profileAccountSettings => 'Account settings';

  @override
  String get profilePrivacy => 'Privacy';

  @override
  String get profilePrivacyInfo =>
      'Videos you choose stay on this device. This version uploads nothing and has no account.';

  @override
  String get profileSubscription => 'Subscription';

  @override
  String get profileGroupSupport => 'Support';

  @override
  String get profileHelp => 'Help';

  @override
  String get profileAbout => 'About ARTY';

  @override
  String get profileAboutBody =>
      'ARTY is a football skills coach in early development. It does not score or analyze videos yet.';
}
