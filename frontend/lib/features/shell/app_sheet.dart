import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/app_bottom_navigation.dart'
    show kMainMaxWidth;
import 'package:material_ui/material_ui.dart';

/// The sheet of the main screens: a title, a close button and a body. It covers the bottom bar,
/// and keeps the theme of the screen it was opened from.
void showAppSheet(
  BuildContext context,
  String title,
  Widget body, {
  required MainColors colors,
}) {
  showModalBottomSheet<void>(
    context: context,
    useRootNavigator: true,
    useSafeArea: true,
    isScrollControlled: true,
    constraints: BoxConstraints(
      maxWidth: kMainMaxWidth,
      maxHeight: MediaQuery.sizeOf(context).height * .85,
    ),
    backgroundColor: colors.background,
    builder: (context) => SafeArea(
      top: false,
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 28),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    title,
                    style: TextStyle(
                      color: colors.text,
                      fontSize: 21,
                      fontWeight: FontWeight.w700,
                      height: 1.2,
                    ),
                  ),
                ),
                CloseButton(
                  color: colors.text,
                  onPressed: () => Navigator.pop(context),
                ),
              ],
            ),
            const SizedBox(height: 12),
            body,
          ],
        ),
      ),
    ),
  );
}

/// One or two sentences in a sheet, in the secondary colour of the screen.
Widget sheetNote(String text, MainColors colors) => Text(
  text,
  style: TextStyle(color: colors.secondary, fontSize: 14, height: 1.3),
);
