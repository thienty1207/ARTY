import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/person_selection/application/trial_summary.dart';
import 'package:arty/features/person_selection/presentation/person_selection_texts.dart';
import 'package:arty/features/person_selection/presentation/person_step_scaffold.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:material_ui/material_ui.dart';

/// What the trial measured, a card for each clip. Every number carries its unit, a value that is
/// missing says why, and the two clips are not compared or judged.
class TrialResultScreen extends StatelessWidget {
  const TrialResultScreen({
    super.key,
    required this.texts,
    required this.summary,
    required this.onChooseAgain,
    required this.onDone,
    this.onBack,
  });

  final PersonSelectionTexts texts;
  final TrialSummary summary;

  /// Chooses the person of one clip again.
  final void Function(VideoRole role) onChooseAgain;
  final VoidCallback onDone;
  final VoidCallback? onBack;

  /// The least width, at the standard text size, for the two cards side by side.
  static const double _sideBySide = 700;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme;
    final scale = MediaQuery.textScalerOf(context).scale(14) / 14;
    final wide = MediaQuery.sizeOf(context).width >= _sideBySide * scale;
    final cards = [
      _card(VideoRole.personal, summary.personal),
      _card(VideoRole.reference, summary.reference),
    ];
    return PersonStepScaffold(
      onBack: onBack,
      maxWidth: wide ? 960 : null,
      content: [
        StepHeading(texts.resultTitle),
        const SizedBox(height: Space.xs),
        Text(texts.resultTrial, style: style.titleSmall),
        const SizedBox(height: Space.s),
        Text(texts.resultAccuracy, style: style.bodyMedium),
        const SizedBox(height: Space.l),
        if (wide)
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(child: cards[0]),
              const SizedBox(width: Space.m),
              Expanded(child: cards[1]),
            ],
          )
        else ...[
          cards[0],
          const SizedBox(height: Space.m),
          cards[1],
        ],
      ],
      actions: [FilledButton(onPressed: onDone, child: Text(texts.done))],
    );
  }

  Widget _card(VideoRole role, ClipSummary? clip) => _ClipCard(
    key: ValueKey(role),
    texts: texts,
    role: role,
    clip: clip,
    onChooseAgain: () => onChooseAgain(role),
  );
}

class _ClipCard extends StatelessWidget {
  const _ClipCard({
    super.key,
    required this.texts,
    required this.role,
    required this.clip,
    required this.onChooseAgain,
  });

  final PersonSelectionTexts texts;
  final VideoRole role;

  /// None when this video was not measured.
  final ClipSummary? clip;
  final VoidCallback onChooseAgain;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme;
    final clip = this.clip;
    return Card(
      margin: EdgeInsets.zero,
      child: Padding(
        padding: const EdgeInsets.all(Space.m),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Semantics(
              header: true,
              child: Text(texts.videoName(role), style: style.titleMedium),
            ),
            const SizedBox(height: Space.s),
            if (clip == null)
              Text(texts.notMeasured, style: style.bodyMedium)
            else
              ..._measured(context, clip),
            const SizedBox(height: Space.m),
            OutlinedButton(
              onPressed: onChooseAgain,
              // Two buttons read alike; a screen reader is told which video this one is for.
              child: Text(
                texts.chooseAgain,
                semanticsLabel:
                    '${texts.chooseAgain}, ${texts.videoName(role)}',
              ),
            ),
          ],
        ),
      ),
    );
  }

  List<Widget> _measured(BuildContext context, ClipSummary clip) {
    final style = Theme.of(context).textTheme;
    final colors = ArtyColors.of(context);
    Widget words(String text) => Padding(
      padding: const EdgeInsets.only(bottom: Space.xs),
      child: Text(text, style: style.bodyMedium),
    );
    Widget note(String text) => Padding(
      padding: const EdgeInsets.only(bottom: Space.s),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.info_outline, size: 20, color: colors.textSecondary),
          const SizedBox(width: Space.s),
          Expanded(child: Text(text, style: style.bodyMedium)),
        ],
      ),
    );
    String seconds(Duration time, {int digits = 2}) =>
        secondsNumber(texts, time, digits: digits);

    final measured = clip.measured;
    final total = clip.total;
    final found = clip.framesWithPerson;
    final frames = clip.frames;
    final markedAt = clip.markedAt;
    final leg = clip.kickingLeg;
    final legMissing = clip.legMissing;
    final reasons = {for (final p in clip.phases) p.missing};
    final phasesMissingAlike = reasons.length == 1 ? reasons.single : null;
    final angleReasons = {
      for (final angle in [clip.knee, clip.hip, clip.trunk]) angle.missing,
    };
    final anglesMissingAlike = angleReasons.length == 1
        ? angleReasons.single
        : null;

    return [
      if (clip.isPartial) note(texts.partlyMeasured),
      words(
        measured != null && total != null
            ? texts.measuredPart(
                seconds(measured, digits: 1),
                seconds(total, digits: 1),
              )
            : texts.lengthUnknown,
      ),
      words(
        found != null && frames != null && frames > 0
            ? texts.framesWithPerson(found, frames, found * 100 ~/ frames)
            : texts.framesUnknown,
      ),
      words(
        markedAt == null
            ? texts.contactNotMarked
            : texts.contactAt(texts.seconds(seconds(markedAt))),
      ),
      // A leg is named only for a mark that the movement supports.
      if (markedAt != null && leg != null) note(texts.contactSupported),
      words(leg == null ? texts.kickingLegUnknown : texts.kickingLeg(leg)),
      // "Not known" alone says as much as "the kicking leg is not known", and a missing mark has
      // just been said.
      if (legMissing != null &&
          legMissing != MissingReason.legUnknown &&
          legMissing != MissingReason.notMarked)
        words(texts.missingReason(legMissing)),
      if (leg != null && clip.otherFootThanNamed)
        note(texts.otherFootThanNamed(leg)),
      _section(context, texts.anglesAtContact),
      if (anglesMissingAlike != null)
        words(texts.notMeasuredBecause(anglesMissingAlike))
      else ...[
        _angle(context, texts.kneeName, clip.knee),
        _angle(context, texts.hipName, clip.hip),
        _angle(context, texts.trunkName, clip.trunk, lean: true),
        if (clip.knee.degrees != null) note(texts.kneeDependsOnMark),
      ],
      _section(context, texts.phasesTitle),
      if (clip.markMayBeWrong) note(texts.markMayBeWrong),
      if (phasesMissingAlike != null)
        words(texts.notFoundBecause(phasesMissingAlike))
      else
        for (final phase in clip.phases)
          _Reading(
            name: texts.phaseName(phase.phase),
            value: switch ((phase.start, phase.end)) {
              (final start?, final end?) => texts.fromTo(
                texts.seconds(seconds(start)),
                texts.seconds(seconds(end)),
              ),
              _ => texts.notFoundBecause(phase.missing ?? MissingReason.other),
            },
          ),
      _Details(texts: texts, clip: clip),
    ];
  }

  Widget _section(BuildContext context, String title) => Padding(
    padding: const EdgeInsets.only(top: Space.s, bottom: Space.s),
    child: Semantics(
      header: true,
      child: Text(title, style: Theme.of(context).textTheme.titleSmall),
    ),
  );

  Widget _angle(
    BuildContext context,
    String name,
    AngleReading reading, {
    bool lean = false,
  }) {
    final degrees = reading.degrees;
    if (degrees == null) {
      return _Reading(
        name: name,
        value: texts.notMeasuredBecause(reading.missing!),
      );
    }
    return _Reading(
      name: name,
      value: lean ? texts.trunkLean(degrees) : texts.degrees(degrees),
      spoken: lean
          ? texts.trunkLeanSpoken(degrees)
          : texts.degreesSpoken(degrees),
      large: true,
    );
  }
}

/// The engine, the model and the methods that made the numbers, closed until asked for.
///
/// Not an `ExpansionTile`: its header asks for less height than it takes, which overflows the page
/// at large text.
class _Details extends StatefulWidget {
  const _Details({required this.texts, required this.clip});

  final PersonSelectionTexts texts;
  final ClipSummary clip;

  @override
  State<_Details> createState() => _DetailsState();
}

class _DetailsState extends State<_Details> {
  bool _open = false;

  @override
  Widget build(BuildContext context) {
    final texts = widget.texts;
    final model = widget.clip.model;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        MergeSemantics(
          child: Semantics(
            expanded: _open,
            child: TextButton.icon(
              onPressed: () => setState(() => _open = !_open),
              icon: Icon(_open ? Icons.expand_less : Icons.expand_more),
              label: Text(
                texts.details,
                semanticsLabel:
                    '${texts.details}, ${texts.videoName(widget.clip.role)}',
              ),
            ),
          ),
        ),
        if (_open) ...[
          for (final line in [
            if (model != null) ...[
              texts.poseModel('${model.id} ${model.variant} ${model.version}'),
              texts.poseRuntime('${model.runtime} ${model.runtimeVersion}'),
            ],
            for (final method in widget.clip.methods)
              texts.methodUsed(method.name, method.version),
          ])
            Text(line, style: Theme.of(context).textTheme.bodySmall),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton(
              onPressed: () =>
                  showLicensePage(context: context, applicationName: 'ARTY'),
              child: Text(texts.licences),
            ),
          ),
        ],
      ],
    );
  }
}

/// A name with its value under it, read as one by a screen reader.
class _Reading extends StatelessWidget {
  const _Reading({
    required this.name,
    required this.value,
    this.spoken,
    this.large = false,
  });

  final String name;
  final String value;

  /// The value as it is heard, where the written one has a symbol.
  final String? spoken;
  final bool large;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: Space.s),
      child: Semantics(
        container: true,
        label: name,
        value: spoken ?? value,
        child: ExcludeSemantics(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                name,
                style: style.bodySmall?.copyWith(
                  color: ArtyColors.of(context).textSecondary,
                ),
              ),
              Text(value, style: large ? style.titleLarge : style.bodyMedium),
            ],
          ),
        ),
      ),
    );
  }
}
