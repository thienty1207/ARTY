import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:material_ui/material_ui.dart' show GlobalMaterialLocalizations;
import 'package:intl/intl.dart' as intl;

import 'app_localizations_en.dart';
import 'app_localizations_vi.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of AppLocalizations
/// returned by `AppLocalizations.of(context)`.
///
/// Applications need to include `AppLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'generated/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: AppLocalizations.localizationsDelegates,
///   supportedLocales: AppLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the AppLocalizations.supportedLocales
/// property.
abstract class AppLocalizations {
  AppLocalizations(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations)!;
  }

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegates.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        ...GlobalMaterialLocalizations.delegates,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[
    Locale('en'),
    Locale('vi'),
  ];

  /// No description provided for @appTitle.
  ///
  /// In en, this message translates to:
  /// **'ARTY'**
  String get appTitle;

  /// No description provided for @homeNewAnalysis.
  ///
  /// In en, this message translates to:
  /// **'Analyze technique'**
  String get homeNewAnalysis;

  /// No description provided for @homeScore.
  ///
  /// In en, this message translates to:
  /// **'Skill score'**
  String get homeScore;

  /// No description provided for @homeTrend.
  ///
  /// In en, this message translates to:
  /// **'in 4 weeks'**
  String get homeTrend;

  /// No description provided for @homeRecent.
  ///
  /// In en, this message translates to:
  /// **'Recent analysis'**
  String get homeRecent;

  /// No description provided for @homePause.
  ///
  /// In en, this message translates to:
  /// **'Pause promotions'**
  String get homePause;

  /// No description provided for @homeResume.
  ///
  /// In en, this message translates to:
  /// **'Resume promotions'**
  String get homeResume;

  /// No description provided for @homeAll.
  ///
  /// In en, this message translates to:
  /// **'See all'**
  String get homeAll;

  /// No description provided for @homeHistory.
  ///
  /// In en, this message translates to:
  /// **'All analyses'**
  String get homeHistory;

  /// No description provided for @homeToday.
  ///
  /// In en, this message translates to:
  /// **'Today'**
  String get homeToday;

  /// No description provided for @homeYesterday.
  ///
  /// In en, this message translates to:
  /// **'Yesterday'**
  String get homeYesterday;

  /// No description provided for @homeShooting.
  ///
  /// In en, this message translates to:
  /// **'Shooting'**
  String get homeShooting;

  /// No description provided for @homeDribbling.
  ///
  /// In en, this message translates to:
  /// **'Dribbling'**
  String get homeDribbling;

  /// No description provided for @homeTab.
  ///
  /// In en, this message translates to:
  /// **'Home'**
  String get homeTab;

  /// No description provided for @homeAnalyze.
  ///
  /// In en, this message translates to:
  /// **'Analyze'**
  String get homeAnalyze;

  /// No description provided for @homeTraining.
  ///
  /// In en, this message translates to:
  /// **'Training'**
  String get homeTraining;

  /// No description provided for @homeProgress.
  ///
  /// In en, this message translates to:
  /// **'Progress'**
  String get homeProgress;

  /// No description provided for @homeProfile.
  ///
  /// In en, this message translates to:
  /// **'Profile'**
  String get homeProfile;

  /// No description provided for @homeAlerts.
  ///
  /// In en, this message translates to:
  /// **'Notifications'**
  String get homeAlerts;

  /// No description provided for @homeNoAlerts.
  ///
  /// In en, this message translates to:
  /// **'No notifications yet.'**
  String get homeNoAlerts;

  /// No description provided for @homeNotAvailable.
  ///
  /// In en, this message translates to:
  /// **'This section is not available yet.'**
  String get homeNotAvailable;

  /// No description provided for @homeSponsored.
  ///
  /// In en, this message translates to:
  /// **'Sponsored'**
  String get homeSponsored;

  /// No description provided for @homeShop.
  ///
  /// In en, this message translates to:
  /// **'Shop now'**
  String get homeShop;

  /// No description provided for @homeDiscover.
  ///
  /// In en, this message translates to:
  /// **'Learn more'**
  String get homeDiscover;

  /// No description provided for @homeDemo.
  ///
  /// In en, this message translates to:
  /// **'Sample data for preview only.'**
  String get homeDemo;

  /// No description provided for @homeNoScore.
  ///
  /// In en, this message translates to:
  /// **'No score yet'**
  String get homeNoScore;

  /// No description provided for @homeFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn’t load your overview.'**
  String get homeFailed;

  /// No description provided for @notFoundTitle.
  ///
  /// In en, this message translates to:
  /// **'Page not found'**
  String get notFoundTitle;

  /// No description provided for @notFoundBody.
  ///
  /// In en, this message translates to:
  /// **'This address does not exist in the app.'**
  String get notFoundBody;

  /// No description provided for @goHome.
  ///
  /// In en, this message translates to:
  /// **'Back to home'**
  String get goHome;

  /// No description provided for @stateLoadingTitle.
  ///
  /// In en, this message translates to:
  /// **'Loading'**
  String get stateLoadingTitle;

  /// No description provided for @stateLoadingBody.
  ///
  /// In en, this message translates to:
  /// **'Please wait a moment.'**
  String get stateLoadingBody;

  /// No description provided for @stateEmptyTitle.
  ///
  /// In en, this message translates to:
  /// **'Nothing here yet'**
  String get stateEmptyTitle;

  /// No description provided for @stateEmptyBody.
  ///
  /// In en, this message translates to:
  /// **'Add a short clip to begin.'**
  String get stateEmptyBody;

  /// No description provided for @stateErrorTitle.
  ///
  /// In en, this message translates to:
  /// **'Could not complete'**
  String get stateErrorTitle;

  /// No description provided for @stateErrorBody.
  ///
  /// In en, this message translates to:
  /// **'Something went wrong on our side. Try again.'**
  String get stateErrorBody;

  /// No description provided for @stateRetry.
  ///
  /// In en, this message translates to:
  /// **'Try again'**
  String get stateRetry;

  /// No description provided for @stateSuccessTitle.
  ///
  /// In en, this message translates to:
  /// **'Ready'**
  String get stateSuccessTitle;

  /// No description provided for @stateSuccessBody.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 item} other{{count} items}}'**
  String stateSuccessBody(int count);

  /// No description provided for @viTitle.
  ///
  /// In en, this message translates to:
  /// **'New analysis'**
  String get viTitle;

  /// No description provided for @viSkillLabel.
  ///
  /// In en, this message translates to:
  /// **'Skill'**
  String get viSkillLabel;

  /// No description provided for @viSkillShooting.
  ///
  /// In en, this message translates to:
  /// **'Basic shooting'**
  String get viSkillShooting;

  /// No description provided for @viFootLabel.
  ///
  /// In en, this message translates to:
  /// **'Dominant foot'**
  String get viFootLabel;

  /// No description provided for @viFootLeft.
  ///
  /// In en, this message translates to:
  /// **'Left'**
  String get viFootLeft;

  /// No description provided for @viFootRight.
  ///
  /// In en, this message translates to:
  /// **'Right'**
  String get viFootRight;

  /// No description provided for @viYourVideo.
  ///
  /// In en, this message translates to:
  /// **'Your video'**
  String get viYourVideo;

  /// No description provided for @viReferenceVideo.
  ///
  /// In en, this message translates to:
  /// **'Reference video'**
  String get viReferenceVideo;

  /// No description provided for @viYourVideoHint.
  ///
  /// In en, this message translates to:
  /// **'A clip of you doing the skill.'**
  String get viYourVideoHint;

  /// No description provided for @viReferenceHint.
  ///
  /// In en, this message translates to:
  /// **'A clip of the technique you want to compare with. Only use a clip you have the right to use.'**
  String get viReferenceHint;

  /// No description provided for @viChoose.
  ///
  /// In en, this message translates to:
  /// **'Choose video'**
  String get viChoose;

  /// No description provided for @viReplace.
  ///
  /// In en, this message translates to:
  /// **'Replace'**
  String get viReplace;

  /// No description provided for @viRemove.
  ///
  /// In en, this message translates to:
  /// **'Remove'**
  String get viRemove;

  /// No description provided for @viPreview.
  ///
  /// In en, this message translates to:
  /// **'Preview'**
  String get viPreview;

  /// No description provided for @viDismiss.
  ///
  /// In en, this message translates to:
  /// **'Dismiss'**
  String get viDismiss;

  /// No description provided for @viPicking.
  ///
  /// In en, this message translates to:
  /// **'Waiting for the picker…'**
  String get viPicking;

  /// No description provided for @viReading.
  ///
  /// In en, this message translates to:
  /// **'Checking the video…'**
  String get viReading;

  /// No description provided for @viMeasuring.
  ///
  /// In en, this message translates to:
  /// **'Checking brightness…'**
  String get viMeasuring;

  /// No description provided for @viDurationSeconds.
  ///
  /// In en, this message translates to:
  /// **'{seconds} s'**
  String viDurationSeconds(String seconds);

  /// No description provided for @viSizeMegabytes.
  ///
  /// In en, this message translates to:
  /// **'{megabytes} MB'**
  String viSizeMegabytes(String megabytes);

  /// No description provided for @viPortrait.
  ///
  /// In en, this message translates to:
  /// **'portrait'**
  String get viPortrait;

  /// No description provided for @viLandscape.
  ///
  /// In en, this message translates to:
  /// **'landscape'**
  String get viLandscape;

  /// No description provided for @viStatusChecked.
  ///
  /// In en, this message translates to:
  /// **'All 3 questions answered'**
  String get viStatusChecked;

  /// No description provided for @viStatusRejected.
  ///
  /// In en, this message translates to:
  /// **'Can\'t be used'**
  String get viStatusRejected;

  /// No description provided for @viStatusNeedsAnswers.
  ///
  /// In en, this message translates to:
  /// **'Needs your answers'**
  String get viStatusNeedsAnswers;

  /// No description provided for @viStatusSuggestions.
  ///
  /// In en, this message translates to:
  /// **'Ready with suggestions'**
  String get viStatusSuggestions;

  /// No description provided for @viStatusActionRequired.
  ///
  /// In en, this message translates to:
  /// **'Action required'**
  String get viStatusActionRequired;

  /// No description provided for @viStatusProcessing.
  ///
  /// In en, this message translates to:
  /// **'Processing'**
  String get viStatusProcessing;

  /// No description provided for @viStatusReadyClip.
  ///
  /// In en, this message translates to:
  /// **'Ready'**
  String get viStatusReadyClip;

  /// No description provided for @viThumbnailLabel.
  ///
  /// In en, this message translates to:
  /// **'{clip}: thumbnail, {duration}'**
  String viThumbnailLabel(String clip, String duration);

  /// No description provided for @viRejEmptyFile.
  ///
  /// In en, this message translates to:
  /// **'The file is empty. Choose a different video.'**
  String get viRejEmptyFile;

  /// No description provided for @viRejNotAVideo.
  ///
  /// In en, this message translates to:
  /// **'This file is not a video ARTY can read. Choose an MP4 or MOV recorded on your phone.'**
  String get viRejNotAVideo;

  /// No description provided for @viRejUnreadable.
  ///
  /// In en, this message translates to:
  /// **'This video could not be opened. It may be damaged or use a format this phone cannot play. Try another video.'**
  String get viRejUnreadable;

  /// No description provided for @viRejCorruptFile.
  ///
  /// In en, this message translates to:
  /// **'The video file looks damaged or incomplete. Copy it again or choose another one.'**
  String get viRejCorruptFile;

  /// No description provided for @viRejAccessDenied.
  ///
  /// In en, this message translates to:
  /// **'ARTY cannot access this file. Choose it again from the picker.'**
  String get viRejAccessDenied;

  /// No description provided for @viRejTimedOut.
  ///
  /// In en, this message translates to:
  /// **'Reading the video took too long. Try again, or choose a shorter clip.'**
  String get viRejTimedOut;

  /// No description provided for @viRejNoVideoTrack.
  ///
  /// In en, this message translates to:
  /// **'This file has sound but no picture. Choose a video.'**
  String get viRejNoVideoTrack;

  /// No description provided for @viRejDurationUnreadable.
  ///
  /// In en, this message translates to:
  /// **'The length of this video cannot be read. Choose a different video.'**
  String get viRejDurationUnreadable;

  /// No description provided for @viRejDurationInvalid.
  ///
  /// In en, this message translates to:
  /// **'This video has no valid length. Choose a different video.'**
  String get viRejDurationInvalid;

  /// No description provided for @viRejDurationExceeded.
  ///
  /// In en, this message translates to:
  /// **'This video is longer than {limitSeconds} seconds. Trim it to {limitSeconds} seconds or less, ideally {minSeconds}–{maxSeconds} seconds.'**
  String viRejDurationExceeded(
    int limitSeconds,
    int minSeconds,
    int maxSeconds,
  );

  /// No description provided for @viRejSizeExceeded.
  ///
  /// In en, this message translates to:
  /// **'This video is larger than {limitMegabytes} MB. Choose a shorter or lower-quality recording.'**
  String viRejSizeExceeded(int limitMegabytes);

  /// No description provided for @viRejDimensionsUnreadable.
  ///
  /// In en, this message translates to:
  /// **'The picture size of this video cannot be read. Choose a different video.'**
  String get viRejDimensionsUnreadable;

  /// No description provided for @viRejContainerUnsupported.
  ///
  /// In en, this message translates to:
  /// **'ARTY accepts MP4 and MOV videos only. Choose one of those.'**
  String get viRejContainerUnsupported;

  /// No description provided for @viRejCodecUnsupported.
  ///
  /// In en, this message translates to:
  /// **'This phone cannot play this video format. Record again in a standard format (H.264 or HEVC) or choose another video.'**
  String get viRejCodecUnsupported;

  /// No description provided for @viRejMetadataInvalid.
  ///
  /// In en, this message translates to:
  /// **'ARTY got details about this video that cannot be right, so it cannot be used. Choose a different video.'**
  String get viRejMetadataInvalid;

  /// No description provided for @viFlagShorter.
  ///
  /// In en, this message translates to:
  /// **'Shorter than {minSeconds} seconds: a very short clip gives less to compare.'**
  String viFlagShorter(int minSeconds);

  /// No description provided for @viFlagLonger.
  ///
  /// In en, this message translates to:
  /// **'Longer than {maxSeconds} seconds: a clip of a single attempt compares better.'**
  String viFlagLonger(int maxSeconds);

  /// No description provided for @viFlagDecodeUnknown.
  ///
  /// In en, this message translates to:
  /// **'{clips, plural, =2{ARTY could not confirm that this phone can play the format of these videos.} other{ARTY could not confirm that this phone can play the video format.}}'**
  String viFlagDecodeUnknown(int clips);

  /// No description provided for @viFlagLowLightMeasured.
  ///
  /// In en, this message translates to:
  /// **'{clips, plural, =2{Both pictures look dark.} other{The picture looks dark.}} Film in better light if you can.'**
  String viFlagLowLightMeasured(int clips);

  /// No description provided for @viFlagLowLightReported.
  ///
  /// In en, this message translates to:
  /// **'You said the light is not good enough. Film in better light if you can.'**
  String get viFlagLowLightReported;

  /// No description provided for @viFlagNotFullBody.
  ///
  /// In en, this message translates to:
  /// **'{clips, plural, =2{You said the whole body is not visible in both videos. Choose or film clips that show head to feet for the whole movement.} other{You said the whole body is not visible. Choose or film a clip that shows head to feet for the whole movement.}}'**
  String viFlagNotFullBody(int clips);

  /// No description provided for @viFlagFullBodyUnsure.
  ///
  /// In en, this message translates to:
  /// **'{clips, plural, =2{You are not sure the whole body is visible in both videos. Watch them again, or choose clips that show head to feet.} other{You are not sure the whole body is visible. Watch the clip again, or choose one that shows head to feet.}}'**
  String viFlagFullBodyUnsure(int clips);

  /// No description provided for @viFlagNotSinglePerson.
  ///
  /// In en, this message translates to:
  /// **'{clips, plural, =2{You said both clips have more than one person. Use clips with only you or only the person you want to compare.} other{You said more than one person is in the clip. Use a clip with only you or only the person you want to compare.}}'**
  String viFlagNotSinglePerson(int clips);

  /// No description provided for @viFlagSinglePersonUnsure.
  ///
  /// In en, this message translates to:
  /// **'{clips, plural, =2{You are not sure both clips show only one person. Watch them again, or choose others.} other{You are not sure only one person is in the clip. Watch it again, or choose another.}}'**
  String viFlagSinglePersonUnsure(int clips);

  /// No description provided for @viFlagAngleMismatch.
  ///
  /// In en, this message translates to:
  /// **'You said the two clips were filmed from different angles. Comparison works best when both are filmed from a similar angle, for example both from the side.'**
  String get viFlagAngleMismatch;

  /// No description provided for @viFlagAngleUnsure.
  ///
  /// In en, this message translates to:
  /// **'You are not sure the two angles are similar. Comparison works best from a similar angle.'**
  String get viFlagAngleUnsure;

  /// No description provided for @viSourceMeasured.
  ///
  /// In en, this message translates to:
  /// **'Measured'**
  String get viSourceMeasured;

  /// No description provided for @viSourceReported.
  ///
  /// In en, this message translates to:
  /// **'You reported'**
  String get viSourceReported;

  /// No description provided for @viSourceUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown'**
  String get viSourceUnknown;

  /// No description provided for @viScopeBoth.
  ///
  /// In en, this message translates to:
  /// **'Both videos'**
  String get viScopeBoth;

  /// No description provided for @viScopeSession.
  ///
  /// In en, this message translates to:
  /// **'The two videos compared'**
  String get viScopeSession;

  /// No description provided for @viQSinglePerson.
  ///
  /// In en, this message translates to:
  /// **'Is only one person in the clip?'**
  String get viQSinglePerson;

  /// No description provided for @viQFullBody.
  ///
  /// In en, this message translates to:
  /// **'Is the whole body visible, head to feet, during the whole movement, with nothing blocking it?'**
  String get viQFullBody;

  /// No description provided for @viQLighting.
  ///
  /// In en, this message translates to:
  /// **'Is there enough light to see the body clearly?'**
  String get viQLighting;

  /// No description provided for @viQAngle.
  ///
  /// In en, this message translates to:
  /// **'Were both clips filmed from a similar angle?'**
  String get viQAngle;

  /// No description provided for @viYes.
  ///
  /// In en, this message translates to:
  /// **'Yes'**
  String get viYes;

  /// No description provided for @viNo.
  ///
  /// In en, this message translates to:
  /// **'No'**
  String get viNo;

  /// No description provided for @viUnsure.
  ///
  /// In en, this message translates to:
  /// **'Not sure'**
  String get viUnsure;

  /// No description provided for @viRightsHeadlinePersonal.
  ///
  /// In en, this message translates to:
  /// **'Use your own video'**
  String get viRightsHeadlinePersonal;

  /// No description provided for @viRightsHeadlineReference.
  ///
  /// In en, this message translates to:
  /// **'Use a reference video'**
  String get viRightsHeadlineReference;

  /// No description provided for @viRightsCheckboxPersonal.
  ///
  /// In en, this message translates to:
  /// **'I appear in this video, or the people in it allowed me to use it, and I may use it in ARTY.'**
  String get viRightsCheckboxPersonal;

  /// No description provided for @viRightsCheckboxReference.
  ///
  /// In en, this message translates to:
  /// **'I have the right to use this reference video for my own training analysis.'**
  String get viRightsCheckboxReference;

  /// No description provided for @viRightsNote.
  ///
  /// In en, this message translates to:
  /// **'The video stays on this phone. Nothing is uploaded.'**
  String get viRightsNote;

  /// No description provided for @viRightsContinue.
  ///
  /// In en, this message translates to:
  /// **'Continue'**
  String get viRightsContinue;

  /// No description provided for @viRightsCancel.
  ///
  /// In en, this message translates to:
  /// **'Cancel'**
  String get viRightsCancel;

  /// No description provided for @viRightsConfirmed.
  ///
  /// In en, this message translates to:
  /// **'Rights confirmed'**
  String get viRightsConfirmed;

  /// No description provided for @viRightsMissing.
  ///
  /// In en, this message translates to:
  /// **'Rights not confirmed'**
  String get viRightsMissing;

  /// No description provided for @viRightsConfirmAction.
  ///
  /// In en, this message translates to:
  /// **'Confirm rights'**
  String get viRightsConfirmAction;

  /// No description provided for @viConsentTitle.
  ///
  /// In en, this message translates to:
  /// **'Analysis on this phone'**
  String get viConsentTitle;

  /// No description provided for @viConsentBody.
  ///
  /// In en, this message translates to:
  /// **'Allow ARTY to analyse these two clips on this phone, for example to measure how bright they are. Nothing is uploaded or sent to anyone. You can withdraw this at any time, and you are asked again if you change a video.'**
  String get viConsentBody;

  /// No description provided for @viConsentCheckbox.
  ///
  /// In en, this message translates to:
  /// **'I allow ARTY to analyse my clips on this phone.'**
  String get viConsentCheckbox;

  /// No description provided for @viPrepare.
  ///
  /// In en, this message translates to:
  /// **'Prepare for analysis'**
  String get viPrepare;

  /// No description provided for @viBlockersTitle.
  ///
  /// In en, this message translates to:
  /// **'Still needed'**
  String get viBlockersTitle;

  /// No description provided for @viBlockerClipMissing.
  ///
  /// In en, this message translates to:
  /// **'{clip}: choose a video.'**
  String viBlockerClipMissing(Object clip);

  /// No description provided for @viBlockerClipRejected.
  ///
  /// In en, this message translates to:
  /// **'{clip}: this video can\'t be used. Replace it.'**
  String viBlockerClipRejected(Object clip);

  /// No description provided for @viBlockerRights.
  ///
  /// In en, this message translates to:
  /// **'{clip}: confirm you have the right to use it.'**
  String viBlockerRights(Object clip);

  /// No description provided for @viBlockerAnswers.
  ///
  /// In en, this message translates to:
  /// **'{clip}: answer the questions.'**
  String viBlockerAnswers(Object clip);

  /// No description provided for @viBlockerSinglePerson.
  ///
  /// In en, this message translates to:
  /// **'{clip}: it must show exactly one person.'**
  String viBlockerSinglePerson(Object clip);

  /// No description provided for @viBlockerFullBody.
  ///
  /// In en, this message translates to:
  /// **'{clip}: it must show the whole body, head to feet. Choose or film another clip.'**
  String viBlockerFullBody(Object clip);

  /// No description provided for @viBlockerConsent.
  ///
  /// In en, this message translates to:
  /// **'Allow analysis on this phone.'**
  String get viBlockerConsent;

  /// No description provided for @viBlockerFoot.
  ///
  /// In en, this message translates to:
  /// **'Choose your dominant foot.'**
  String get viBlockerFoot;

  /// No description provided for @viBlockerAngle.
  ///
  /// In en, this message translates to:
  /// **'Say whether both clips have a similar angle.'**
  String get viBlockerAngle;

  /// No description provided for @viBlockerChecks.
  ///
  /// In en, this message translates to:
  /// **'Wait for the checks to finish.'**
  String get viBlockerChecks;

  /// No description provided for @viReadyTitle.
  ///
  /// In en, this message translates to:
  /// **'Videos ready'**
  String get viReadyTitle;

  /// No description provided for @viReadyBody.
  ///
  /// In en, this message translates to:
  /// **'Both clips are checked and prepared on this phone. Analysis is not available in this version yet. Nothing was uploaded.'**
  String get viReadyBody;

  /// No description provided for @viPreviewTitle.
  ///
  /// In en, this message translates to:
  /// **'{clip}: preview'**
  String viPreviewTitle(String clip);

  /// No description provided for @viPlay.
  ///
  /// In en, this message translates to:
  /// **'Play'**
  String get viPlay;

  /// No description provided for @viPause.
  ///
  /// In en, this message translates to:
  /// **'Pause'**
  String get viPause;

  /// No description provided for @viClose.
  ///
  /// In en, this message translates to:
  /// **'Close'**
  String get viClose;

  /// No description provided for @viPreviewError.
  ///
  /// In en, this message translates to:
  /// **'This video could not be played here.'**
  String get viPreviewError;

  /// No description provided for @viPreviewLoading.
  ///
  /// In en, this message translates to:
  /// **'Opening the video…'**
  String get viPreviewLoading;

  /// No description provided for @viStepLabel.
  ///
  /// In en, this message translates to:
  /// **'Step {current} of {total}: {name}'**
  String viStepLabel(int current, int total, String name);

  /// No description provided for @viStepAdd.
  ///
  /// In en, this message translates to:
  /// **'Add videos'**
  String get viStepAdd;

  /// No description provided for @viStepReview.
  ///
  /// In en, this message translates to:
  /// **'Review'**
  String get viStepReview;

  /// No description provided for @viStepConfirm.
  ///
  /// In en, this message translates to:
  /// **'Confirm'**
  String get viStepConfirm;

  /// No description provided for @viAddHeading.
  ///
  /// In en, this message translates to:
  /// **'Add your videos'**
  String get viAddHeading;

  /// No description provided for @viAddSub.
  ///
  /// In en, this message translates to:
  /// **'Compare your technique with a reference clip.'**
  String get viAddSub;

  /// No description provided for @viLimitsLine.
  ///
  /// In en, this message translates to:
  /// **'Up to {limitSeconds} s and {limitMegabytes} MB each. {minSeconds}–{maxSeconds} s works best.'**
  String viLimitsLine(
    int limitSeconds,
    int limitMegabytes,
    int minSeconds,
    int maxSeconds,
  );

  /// No description provided for @viTipsTitle.
  ///
  /// In en, this message translates to:
  /// **'Recording tips'**
  String get viTipsTitle;

  /// No description provided for @viTip1.
  ///
  /// In en, this message translates to:
  /// **'Film from the side with your whole body in view, head to feet.'**
  String get viTip1;

  /// No description provided for @viTip2.
  ///
  /// In en, this message translates to:
  /// **'Keep the phone steady, about hip height.'**
  String get viTip2;

  /// No description provided for @viTip3.
  ///
  /// In en, this message translates to:
  /// **'Use good light and have only one person in the shot.'**
  String get viTip3;

  /// No description provided for @viTip4.
  ///
  /// In en, this message translates to:
  /// **'Film both clips from a similar angle.'**
  String get viTip4;

  /// No description provided for @viContinue.
  ///
  /// In en, this message translates to:
  /// **'Continue'**
  String get viContinue;

  /// No description provided for @viBack.
  ///
  /// In en, this message translates to:
  /// **'Back'**
  String get viBack;

  /// No description provided for @viAddNeedBoth.
  ///
  /// In en, this message translates to:
  /// **'Add both videos to continue.'**
  String get viAddNeedBoth;

  /// No description provided for @viAddFixRejected.
  ///
  /// In en, this message translates to:
  /// **'Replace the video that can\'t be used to continue.'**
  String get viAddFixRejected;

  /// No description provided for @viReviewHeading.
  ///
  /// In en, this message translates to:
  /// **'Review your videos'**
  String get viReviewHeading;

  /// No description provided for @viReviewSub.
  ///
  /// In en, this message translates to:
  /// **'Watch each clip, then answer three quick questions. ARTY does not check them yet: your answers are recorded as yours.'**
  String get viReviewSub;

  /// No description provided for @viAnswerQuestions.
  ///
  /// In en, this message translates to:
  /// **'Answer questions'**
  String get viAnswerQuestions;

  /// No description provided for @viEditAnswers.
  ///
  /// In en, this message translates to:
  /// **'Edit answers'**
  String get viEditAnswers;

  /// No description provided for @viHideAnswers.
  ///
  /// In en, this message translates to:
  /// **'Hide answers'**
  String get viHideAnswers;

  /// No description provided for @viQuestionsProgress.
  ///
  /// In en, this message translates to:
  /// **'{answered} of {total} answered'**
  String viQuestionsProgress(int answered, int total);

  /// No description provided for @viQuestionsTitle.
  ///
  /// In en, this message translates to:
  /// **'{clip}: quality questions'**
  String viQuestionsTitle(String clip);

  /// No description provided for @viReviewNeedAnswers.
  ///
  /// In en, this message translates to:
  /// **'Answer the questions for both videos to continue.'**
  String get viReviewNeedAnswers;

  /// No description provided for @viConfirmHeading.
  ///
  /// In en, this message translates to:
  /// **'Confirm and prepare'**
  String get viConfirmHeading;

  /// No description provided for @viConfirmSub.
  ///
  /// In en, this message translates to:
  /// **'Check the summary, then prepare your videos on this phone.'**
  String get viConfirmSub;

  /// No description provided for @viSummaryTitle.
  ///
  /// In en, this message translates to:
  /// **'Selected videos'**
  String get viSummaryTitle;

  /// No description provided for @viQualityTitle.
  ///
  /// In en, this message translates to:
  /// **'Quality check'**
  String get viQualityTitle;

  /// No description provided for @viQualityNone.
  ///
  /// In en, this message translates to:
  /// **'No problems found.'**
  String get viQualityNone;

  /// No description provided for @viFix.
  ///
  /// In en, this message translates to:
  /// **'Fix'**
  String get viFix;

  /// No description provided for @viRejectedTitle.
  ///
  /// In en, this message translates to:
  /// **'These videos can\'t be compared yet'**
  String get viRejectedTitle;

  /// No description provided for @viRejectedBody.
  ///
  /// In en, this message translates to:
  /// **'ARTY can\'t use at least one video. Replace it and try again. Nothing was uploaded.'**
  String get viRejectedBody;

  /// No description provided for @viRejectedWhich.
  ///
  /// In en, this message translates to:
  /// **'To fix: {videos}.'**
  String viRejectedWhich(String videos);

  /// No description provided for @viReplaceVideo.
  ///
  /// In en, this message translates to:
  /// **'Replace video'**
  String get viReplaceVideo;

  /// No description provided for @viEditVideos.
  ///
  /// In en, this message translates to:
  /// **'Edit videos'**
  String get viEditVideos;

  /// No description provided for @viEdit.
  ///
  /// In en, this message translates to:
  /// **'Edit'**
  String get viEdit;

  /// No description provided for @viFlagLowLightUnsure.
  ///
  /// In en, this message translates to:
  /// **'You are not sure the light is good enough. Check that the body is clearly visible, or film in better light.'**
  String get viFlagLowLightUnsure;

  /// No description provided for @viBlockerReplacement.
  ///
  /// In en, this message translates to:
  /// **'{clip}: the new video was not added. Try again or keep the current one.'**
  String viBlockerReplacement(String clip);

  /// No description provided for @viBlockerRole.
  ///
  /// In en, this message translates to:
  /// **'{clip}: say which video this is.'**
  String viBlockerRole(String clip);

  /// No description provided for @viReplaceKeptOld.
  ///
  /// In en, this message translates to:
  /// **'The previous video is still selected.'**
  String get viReplaceKeptOld;

  /// No description provided for @viTryAgain.
  ///
  /// In en, this message translates to:
  /// **'Try again'**
  String get viTryAgain;

  /// No description provided for @viKeepCurrent.
  ///
  /// In en, this message translates to:
  /// **'Keep current video'**
  String get viKeepCurrent;

  /// No description provided for @viFixReplacement.
  ///
  /// In en, this message translates to:
  /// **'Try again or keep the current video to continue.'**
  String get viFixReplacement;

  /// No description provided for @viRecoveredText.
  ///
  /// In en, this message translates to:
  /// **'ARTY was closed while you were choosing a video, and this one came back. Which video is it?'**
  String get viRecoveredText;

  /// No description provided for @viRecoveredPersonal.
  ///
  /// In en, this message translates to:
  /// **'It\'s my video'**
  String get viRecoveredPersonal;

  /// No description provided for @viRecoveredReference.
  ///
  /// In en, this message translates to:
  /// **'It\'s the reference'**
  String get viRecoveredReference;

  /// No description provided for @viActionFor.
  ///
  /// In en, this message translates to:
  /// **'{action}: {clip}'**
  String viActionFor(String action, String clip);

  /// No description provided for @viAddNeedOne.
  ///
  /// In en, this message translates to:
  /// **'Still missing: {clip}.'**
  String viAddNeedOne(String clip);

  /// No description provided for @homeEmptyTitle.
  ///
  /// In en, this message translates to:
  /// **'No analyses yet'**
  String get homeEmptyTitle;

  /// No description provided for @homeEmptyBody.
  ///
  /// In en, this message translates to:
  /// **'Your first one will appear here. Nothing is shown until you have real results.'**
  String get homeEmptyBody;

  /// No description provided for @analyzeSubtitle.
  ///
  /// In en, this message translates to:
  /// **'Choose your analysis mode'**
  String get analyzeSubtitle;

  /// No description provided for @analyzeIdolTitle.
  ///
  /// In en, this message translates to:
  /// **'Compare with Idol'**
  String get analyzeIdolTitle;

  /// No description provided for @analyzeIdolBody.
  ///
  /// In en, this message translates to:
  /// **'Compare your technique with a reference video.'**
  String get analyzeIdolBody;

  /// No description provided for @analyzeMineTitle.
  ///
  /// In en, this message translates to:
  /// **'Analyze My Technique'**
  String get analyzeMineTitle;

  /// No description provided for @analyzeMineBody.
  ///
  /// In en, this message translates to:
  /// **'Feedback from a single video of you.'**
  String get analyzeMineBody;

  /// No description provided for @analyzeSelfTitle.
  ///
  /// In en, this message translates to:
  /// **'Compare with Myself'**
  String get analyzeSelfTitle;

  /// No description provided for @analyzeSelfBody.
  ///
  /// In en, this message translates to:
  /// **'Compare a new video with an earlier one of yours.'**
  String get analyzeSelfBody;

  /// No description provided for @soonBadge.
  ///
  /// In en, this message translates to:
  /// **'Coming soon'**
  String get soonBadge;

  /// No description provided for @soonBody.
  ///
  /// In en, this message translates to:
  /// **'This mode is not available yet. ARTY cannot analyze with it.'**
  String get soonBody;

  /// No description provided for @trainingEmptyTitle.
  ///
  /// In en, this message translates to:
  /// **'Your training starts here'**
  String get trainingEmptyTitle;

  /// No description provided for @trainingEmptyBody.
  ///
  /// In en, this message translates to:
  /// **'Analyze your technique to discover what to improve.'**
  String get trainingEmptyBody;

  /// No description provided for @trainingCurrent.
  ///
  /// In en, this message translates to:
  /// **'Current session'**
  String get trainingCurrent;

  /// No description provided for @trainingContinue.
  ///
  /// In en, this message translates to:
  /// **'Continue training'**
  String get trainingContinue;

  /// No description provided for @trainingDrills.
  ///
  /// In en, this message translates to:
  /// **'Recommended drills'**
  String get trainingDrills;

  /// No description provided for @trainingHistory.
  ///
  /// In en, this message translates to:
  /// **'Recent sessions'**
  String get trainingHistory;

  /// No description provided for @trainingDrillsDone.
  ///
  /// In en, this message translates to:
  /// **'{done} of {total} drills done'**
  String trainingDrillsDone(int done, int total);

  /// No description provided for @trainingMinutes.
  ///
  /// In en, this message translates to:
  /// **'{minutes} min'**
  String trainingMinutes(int minutes);

  /// No description provided for @trainingDone.
  ///
  /// In en, this message translates to:
  /// **'Done'**
  String get trainingDone;

  /// No description provided for @trainingNotStarted.
  ///
  /// In en, this message translates to:
  /// **'Not started'**
  String get trainingNotStarted;

  /// No description provided for @trainingPreviewOnly.
  ///
  /// In en, this message translates to:
  /// **'Training sessions are not available yet. This is sample data.'**
  String get trainingPreviewOnly;

  /// No description provided for @progressEmptyTitle.
  ///
  /// In en, this message translates to:
  /// **'No progress yet'**
  String get progressEmptyTitle;

  /// No description provided for @progressEmptyBody.
  ///
  /// In en, this message translates to:
  /// **'Your score and history appear after your first real analysis. Nothing is shown before that.'**
  String get progressEmptyBody;

  /// No description provided for @progressBreakdown.
  ///
  /// In en, this message translates to:
  /// **'Skill breakdown'**
  String get progressBreakdown;

  /// No description provided for @progressHistory.
  ///
  /// In en, this message translates to:
  /// **'Session history'**
  String get progressHistory;

  /// No description provided for @progressPassing.
  ///
  /// In en, this message translates to:
  /// **'Passing'**
  String get progressPassing;

  /// No description provided for @progressFirstTouch.
  ///
  /// In en, this message translates to:
  /// **'First touch'**
  String get progressFirstTouch;

  /// No description provided for @progressFourWeeksAgo.
  ///
  /// In en, this message translates to:
  /// **'4 weeks ago'**
  String get progressFourWeeksAgo;

  /// No description provided for @progressTwoWeeksAgo.
  ///
  /// In en, this message translates to:
  /// **'2 weeks ago'**
  String get progressTwoWeeksAgo;

  /// No description provided for @progressNow.
  ///
  /// In en, this message translates to:
  /// **'Now'**
  String get progressNow;

  /// No description provided for @progressChartLabel.
  ///
  /// In en, this message translates to:
  /// **'Skill score over the last 4 weeks, from {first} to {last} out of 100.'**
  String progressChartLabel(int first, int last);

  /// No description provided for @profileGuestName.
  ///
  /// In en, this message translates to:
  /// **'Player profile'**
  String get profileGuestName;

  /// No description provided for @profileGuestBody.
  ///
  /// In en, this message translates to:
  /// **'Accounts are not available yet.'**
  String get profileGuestBody;

  /// No description provided for @profileGroupPlayer.
  ///
  /// In en, this message translates to:
  /// **'Player'**
  String get profileGroupPlayer;

  /// No description provided for @profileEdit.
  ///
  /// In en, this message translates to:
  /// **'Edit profile'**
  String get profileEdit;

  /// No description provided for @profilePosition.
  ///
  /// In en, this message translates to:
  /// **'Playing position'**
  String get profilePosition;

  /// No description provided for @profileFoot.
  ///
  /// In en, this message translates to:
  /// **'Dominant foot'**
  String get profileFoot;

  /// No description provided for @profileFavourite.
  ///
  /// In en, this message translates to:
  /// **'Favourite player'**
  String get profileFavourite;

  /// No description provided for @profileGoals.
  ///
  /// In en, this message translates to:
  /// **'Training goals'**
  String get profileGoals;

  /// No description provided for @profileGroupPreferences.
  ///
  /// In en, this message translates to:
  /// **'Preferences'**
  String get profileGroupPreferences;

  /// No description provided for @profileLanguage.
  ///
  /// In en, this message translates to:
  /// **'Language'**
  String get profileLanguage;

  /// No description provided for @profileLanguageName.
  ///
  /// In en, this message translates to:
  /// **'English'**
  String get profileLanguageName;

  /// No description provided for @profileLanguageInfo.
  ///
  /// In en, this message translates to:
  /// **'ARTY follows the language of your phone: English or Vietnamese.'**
  String get profileLanguageInfo;

  /// No description provided for @profileAppearance.
  ///
  /// In en, this message translates to:
  /// **'Appearance'**
  String get profileAppearance;

  /// No description provided for @profileAppearanceValue.
  ///
  /// In en, this message translates to:
  /// **'Follows your phone'**
  String get profileAppearanceValue;

  /// No description provided for @profileAppearanceInfo.
  ///
  /// In en, this message translates to:
  /// **'ARTY follows your phone\'s light or dark setting. Home and the bottom bar are always dark.'**
  String get profileAppearanceInfo;

  /// No description provided for @profileGroupAccount.
  ///
  /// In en, this message translates to:
  /// **'Account'**
  String get profileGroupAccount;

  /// No description provided for @profileAccountSettings.
  ///
  /// In en, this message translates to:
  /// **'Account settings'**
  String get profileAccountSettings;

  /// No description provided for @profilePrivacy.
  ///
  /// In en, this message translates to:
  /// **'Privacy'**
  String get profilePrivacy;

  /// No description provided for @profilePrivacyInfo.
  ///
  /// In en, this message translates to:
  /// **'Videos you choose stay on this device. This version uploads nothing and has no account.'**
  String get profilePrivacyInfo;

  /// No description provided for @profileSubscription.
  ///
  /// In en, this message translates to:
  /// **'Subscription'**
  String get profileSubscription;

  /// No description provided for @profileGroupSupport.
  ///
  /// In en, this message translates to:
  /// **'Support'**
  String get profileGroupSupport;

  /// No description provided for @profileHelp.
  ///
  /// In en, this message translates to:
  /// **'Help'**
  String get profileHelp;

  /// No description provided for @profileAbout.
  ///
  /// In en, this message translates to:
  /// **'About ARTY'**
  String get profileAbout;

  /// No description provided for @profileAboutBody.
  ///
  /// In en, this message translates to:
  /// **'ARTY is a football skills coach in early development. It does not score or analyze videos yet.'**
  String get profileAboutBody;
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(lookupAppLocalizations(locale));
  }

  @override
  bool isSupported(Locale locale) =>
      <String>['en', 'vi'].contains(locale.languageCode);

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

AppLocalizations lookupAppLocalizations(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'en':
      return AppLocalizationsEn();
    case 'vi':
      return AppLocalizationsVi();
  }

  throw FlutterError(
    'AppLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
