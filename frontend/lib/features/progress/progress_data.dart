import 'package:arty/core/preview/preview_config.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

enum SkillArea { shooting, dribbling, passing, firstTouch }

/// Latest score of each skill, 0 to 100.
typedef SkillBreakdown = Map<SkillArea, int>;

// The score, its trend and the history come from `homeProvider` (one source). Only the split by
// skill is extra, and no measurement produces it yet, so a release build has none.
final skillBreakdownProvider = Provider<SkillBreakdown>(
  (ref) => kPreviewEnabled ? _sample : const {},
);

const SkillBreakdown _sample = {
  SkillArea.shooting: 78,
  SkillArea.dribbling: 72,
  SkillArea.passing: 80,
  SkillArea.firstTouch: 76,
};
