import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/features/shell/sample_text.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class PlayerProfile {
  const PlayerProfile({
    required this.name,
    this.avatar,
    this.position,
    this.foot,
  });

  final SampleText name;
  final String? avatar;
  final SampleText? position;
  final SampleText? foot;
}

// There is no account yet (SPEC-007), so a release build has no profile at all: no invented
// name, picture or plan. A debug build shows a sample to review the layout.
final profileProvider = Provider<PlayerProfile?>(
  (ref) => kPreviewEnabled ? _sample : null,
);

const _sample = PlayerProfile(
  name: SampleText('Sample Player', 'Cầu thủ mẫu'),
  avatar: 'assets/home/player.jpg',
  position: SampleText('Central midfielder', 'Tiền vệ trung tâm'),
  foot: SampleText('Right foot', 'Chân phải'),
);
