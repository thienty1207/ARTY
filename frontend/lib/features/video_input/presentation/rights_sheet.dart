import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/video_input/domain/video_role.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

/// Asks the user to confirm the right to use the video, BEFORE the picker opens. The box starts
/// unchecked and Continue stays off until it is ticked. Returns `true` only on Continue.
Future<bool> showRightsSheet(BuildContext context, VideoRole role) async {
  // A second activation that lands before the sheet covers the button must not open another.
  if (!(ModalRoute.of(context)?.isCurrent ?? true)) return false;
  final result = await showModalBottomSheet<bool>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => _RightsSheet(role: role),
  );
  return result ?? false;
}

/// Closes this sheet once. With a screen reader on, a fast double click on the web arrives as
/// two actions before the next frame; a second `pop` would close the screen under the sheet and
/// lose the session.
void _close(BuildContext context, bool confirmed) {
  if (ModalRoute.of(context)?.isCurrent ?? false) {
    Navigator.of(context).pop(confirmed);
  }
}

class _RightsSheet extends StatefulWidget {
  const _RightsSheet({required this.role});

  final VideoRole role;

  @override
  State<_RightsSheet> createState() => _RightsSheetState();
}

class _RightsSheetState extends State<_RightsSheet> {
  bool _confirmed = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final personal = widget.role == VideoRole.personal;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(Space.l, 0, Space.l, Space.l),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Semantics(
              header: true,
              child: Text(
                personal
                    ? l10n.viRightsHeadlinePersonal
                    : l10n.viRightsHeadlineReference,
                style: text.titleLarge,
              ),
            ),
            const SizedBox(height: Space.s),
            Text(l10n.viRightsNote, style: text.bodyMedium),
            const SizedBox(height: Space.m),
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              value: _confirmed,
              onChanged: (value) => setState(() => _confirmed = value ?? false),
              title: Text(
                personal
                    ? l10n.viRightsCheckboxPersonal
                    : l10n.viRightsCheckboxReference,
              ),
            ),
            const SizedBox(height: Space.m),
            // A Wrap, not a Row: with large text the two buttons go on two lines instead of
            // running out of the sheet.
            Wrap(
              alignment: WrapAlignment.end,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: Space.s,
              runSpacing: Space.xs,
              children: [
                TextButton(
                  onPressed: () => _close(context, false),
                  child: Text(l10n.viRightsCancel),
                ),
                FilledButton(
                  onPressed: _confirmed ? () => _close(context, true) : null,
                  child: Text(l10n.viRightsContinue),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
