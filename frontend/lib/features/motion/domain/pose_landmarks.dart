/// The 33 MediaPipe Pose landmarks in model order (the order of every PoseSequence row).
/// Names are anatomical for the person as the model sees them; mirroring is not detectable.
library;

const poseLandmarks = <String>[
  'nose',
  'left_eye_inner',
  'left_eye',
  'left_eye_outer',
  'right_eye_inner',
  'right_eye',
  'right_eye_outer',
  'left_ear',
  'right_ear',
  'mouth_left',
  'mouth_right',
  'left_shoulder',
  'right_shoulder',
  'left_elbow',
  'right_elbow',
  'left_wrist',
  'right_wrist',
  'left_pinky',
  'right_pinky',
  'left_index',
  'right_index',
  'left_thumb',
  'right_thumb',
  'left_hip',
  'right_hip',
  'left_knee',
  'right_knee',
  'left_ankle',
  'right_ankle',
  'left_heel',
  'right_heel',
  'left_foot_index',
  'right_foot_index',
];

final landmarkIndex = Map<String, int>.unmodifiable({
  for (var i = 0; i < poseLandmarks.length; i++) poseLandmarks[i]: i,
});

int get landmarkCount => poseLandmarks.length;
