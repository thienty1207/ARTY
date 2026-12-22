import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/profile/profile_data.dart';
import 'package:arty/features/shell/app_sheet.dart';
import 'package:arty/features/shell/app_tab.dart';
import 'package:arty/features/shell/tab_page.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

/// The Profile tab: a foundation until accounts exist (SPEC-007). Rows that would need one say
/// they are not available; language, appearance, privacy and about explain what is true today.
/// There is no sign-in, sign-out or deletion to pretend with.
class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = AppLocalizations.of(context);
    final colors = MainColors.of(context);
    final player = ref.watch(profileProvider);
    final language = Localizations.localeOf(context).languageCode;

    void explain(String title, String body) =>
        showAppSheet(context, title, sheetNote(body, colors), colors: colors);
    _Item soon(IconData icon, String title, {String? value}) => _Item(
      icon,
      title,
      value: value ?? t.soonBadge,
      onTap: () => explain(title, t.homeNotAvailable),
    );

    return TabPage(
      tab: AppTab.profile,
      title: t.homeProfile,
      children: [
        _Header(
          name: player?.name.of(language) ?? t.profileGuestName,
          detail: player == null ? t.profileGuestBody : t.homeDemo,
          avatar: player?.avatar,
        ),
        _Group(t.profileGroupPlayer, [
          soon(Icons.edit_outlined, t.profileEdit),
          soon(
            Icons.sports_outlined,
            t.profilePosition,
            value: player?.position?.of(language),
          ),
          soon(
            Icons.directions_run_outlined,
            t.profileFoot,
            value: player?.foot?.of(language),
          ),
          soon(Icons.star_outline_rounded, t.profileFavourite),
          soon(Icons.flag_outlined, t.profileGoals),
        ]),
        _Group(t.profileGroupPreferences, [
          _Item(
            Icons.language_rounded,
            t.profileLanguage,
            value: t.profileLanguageName,
            onTap: () => explain(t.profileLanguage, t.profileLanguageInfo),
          ),
          _Item(
            Icons.contrast_rounded,
            t.profileAppearance,
            value: t.profileAppearanceValue,
            onTap: () => explain(t.profileAppearance, t.profileAppearanceInfo),
          ),
        ]),
        _Group(t.profileGroupAccount, [
          soon(Icons.manage_accounts_outlined, t.profileAccountSettings),
          _Item(
            Icons.lock_outline_rounded,
            t.profilePrivacy,
            onTap: () => explain(t.profilePrivacy, t.profilePrivacyInfo),
          ),
          soon(Icons.card_membership_outlined, t.profileSubscription),
        ]),
        _Group(t.profileGroupSupport, [
          soon(Icons.help_outline_rounded, t.profileHelp),
          _Item(
            Icons.info_outline_rounded,
            t.profileAbout,
            onTap: () => explain(t.profileAbout, t.profileAboutBody),
          ),
        ]),
      ],
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.name, required this.detail, this.avatar});
  final String name;
  final String detail;
  final String? avatar;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return MergeSemantics(
      child: Row(
        children: [
          if (avatar case final avatar?)
            ClipOval(
              child: ExcludeSemantics(
                child: Image.asset(
                  avatar,
                  width: 72,
                  height: 72,
                  fit: BoxFit.cover,
                ),
              ),
            )
          else
            Icon(
              Icons.account_circle_outlined,
              size: 72,
              color: colors.secondary,
            ),
          const SizedBox(width: 16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  name,
                  style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.w800,
                    height: 1.25,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  detail,
                  style: TextStyle(
                    color: colors.secondary,
                    fontSize: 13,
                    height: 1.3,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Item {
  const _Item(this.icon, this.title, {this.value, required this.onTap});
  final IconData icon;
  final String title;
  final String? value;
  final VoidCallback onTap;
}

/// A heading and its rows on one surface, separated by hairlines.
class _Group extends StatelessWidget {
  const _Group(this.title, this.items);
  final String title;
  final List<_Item> items;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SectionTitle(title),
          const SizedBox(height: 8),
          MainCard(
            child: Column(
              children: [
                for (final (index, item) in items.indexed) ...[
                  if (index > 0)
                    Divider(color: colors.border, height: 1, indent: 52),
                  _Row(item),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row(this.item);
  final _Item item;

  @override
  Widget build(BuildContext context) {
    final colors = MainColors.of(context);
    final value = item.value;
    return MergeSemantics(
      child: Semantics(
        button: true,
        child: InkWell(
          onTap: item.onTap,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 56),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              child: Row(
                children: [
                  Icon(item.icon, size: 22, color: colors.secondary),
                  const SizedBox(width: 16),
                  // The value goes under the title, so long values never squeeze it.
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(item.title, style: const TextStyle(fontSize: 15)),
                        if (value != null)
                          Text(
                            value,
                            style: TextStyle(
                              color: colors.secondary,
                              fontSize: 13,
                              height: 1.3,
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  Icon(Icons.chevron_right_rounded, color: colors.secondary),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
