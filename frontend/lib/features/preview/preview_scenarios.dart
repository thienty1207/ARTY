import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Synthetic scenarios for the screen gallery. Nothing here is real data and nothing is
/// reachable in a release build.
enum PreviewScenario { loading, empty, error, success }

class SampleItem {
  const SampleItem({required this.title, required this.detail});

  final String title;
  final String detail;
}

/// Port used by the gallery screens; the only implementation is the fake below.
abstract interface class SampleRepository {
  Future<List<SampleItem>> load();
}

class FakeSampleRepository implements SampleRepository {
  const FakeSampleRepository(this.scenario);

  final PreviewScenario scenario;

  @override
  Future<List<SampleItem>> load() {
    switch (scenario) {
      case PreviewScenario.loading:
        // Never completes: the screen stays in its loading state.
        return Completer<List<SampleItem>>().future;
      case PreviewScenario.empty:
        return Future.value(const <SampleItem>[]);
      case PreviewScenario.error:
        return Future.error(
          StateError('SYNTHETIC-DEMO failure (no real service was called)'),
        );
      case PreviewScenario.success:
        return Future.value(const [
          SampleItem(
            title: 'Sample clip A',
            detail: 'SYNTHETIC-DEMO · 0:08 · side view',
          ),
          SampleItem(
            title: 'Sample clip B',
            detail: 'SYNTHETIC-DEMO · 0:11 · front view',
          ),
          SampleItem(
            title: 'Sample clip C',
            detail: 'SYNTHETIC-DEMO · 0:06 · side view',
          ),
        ]);
    }
  }
}

/// One repository per scenario, so the gallery needs no nested provider scopes.
final sampleRepositoryProvider =
    Provider.family<SampleRepository, PreviewScenario>(
      (ref, scenario) => FakeSampleRepository(scenario),
    );

final sampleItemsProvider =
    FutureProvider.family<List<SampleItem>, PreviewScenario>(
      (ref, scenario) => ref.watch(sampleRepositoryProvider(scenario)).load(),
    );

/// Counter used to demonstrate that Hot Reload keeps state (and Hot Restart does not).
class ProbeCounter extends Notifier<int> {
  @override
  int build() => 0;

  void increment() => state++;
}

final probeCounterProvider = NotifierProvider<ProbeCounter, int>(
  ProbeCounter.new,
);
