import 'dart:async';

import 'package:arty/core/theme/app_theme.dart';
import 'package:arty/features/shell/home_data.dart';
import 'package:arty/l10n/generated/app_localizations.dart';
import 'package:material_ui/material_ui.dart';

class PromotionCarousel extends StatefulWidget {
  const PromotionCarousel({
    required this.items,
    required this.onOpen,
    super.key,
  });
  final List<Promotion> items;
  final ValueChanged<Promotion> onOpen;
  @override
  State<PromotionCarousel> createState() => _PromotionCarouselState();
}

class _PromotionCarouselState extends State<PromotionCarousel>
    with WidgetsBindingObserver {
  final _pages = PageController();
  Timer? _timer;
  int _selected = 0;
  bool _active = true;
  bool _visible = false;
  bool _paused = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _visible =
        (ModalRoute.isCurrentOf(context) ?? true) &&
        TickerMode.valuesOf(context).enabled &&
        !MediaQuery.disableAnimationsOf(context) &&
        !MediaQuery.accessibleNavigationOf(context);
    _schedule();
  }

  @override
  void didUpdateWidget(PromotionCarousel old) {
    super.didUpdateWidget(old);
    if (_selected >= widget.items.length) {
      _selected = 0;
      if (_pages.hasClients) _pages.jumpToPage(0);
    }
    _schedule();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _active = state == AppLifecycleState.resumed;
    _schedule();
  }

  void _schedule() {
    _timer?.cancel();
    if (!_active || !_visible || _paused || widget.items.length < 2) return;
    _timer = Timer(const Duration(seconds: 7), () {
      if (_pages.hasClients && !_pages.position.isScrollingNotifier.value) {
        _pages.animateToPage(
          (_selected + 1) % widget.items.length,
          duration: const Duration(milliseconds: 350),
          curve: Curves.easeOutCubic,
        );
      }
      _schedule();
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    _pages.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (widget.items.isEmpty) return const SizedBox.shrink();
    return Column(
      children: [
        AspectRatio(
          aspectRatio: 2.2,
          child: DecoratedBox(
            position: DecorationPosition.foreground,
            decoration: BoxDecoration(
              border: Border.all(color: HomeColors.line),
              borderRadius: BorderRadius.circular(16),
            ),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(16),
              child: Listener(
                onPointerDown: (_) => _timer?.cancel(),
                onPointerUp: (_) => _schedule(),
                onPointerCancel: (_) => _schedule(),
                child: PageView.builder(
                  controller: _pages,
                  itemCount: widget.items.length,
                  onPageChanged: (value) {
                    setState(() => _selected = value);
                    _schedule();
                  },
                  itemBuilder: (context, index) {
                    final item = widget.items[index];
                    return _PromotionTile(item, () => widget.onOpen(item));
                  },
                ),
              ),
            ),
          ),
        ),
        if (widget.items.length > 1)
          // The dots stay small; what can be pressed or focused is at least 48 x 48.
          MergeSemantics(
            child: Semantics(
              button: true,
              label: _paused
                  ? AppLocalizations.of(context).homeResume
                  : AppLocalizations.of(context).homePause,
              child: InkWell(
                customBorder: const StadiumBorder(),
                focusColor: HomeColors.lime.withValues(alpha: .28),
                onTap: () {
                  setState(() => _paused = !_paused);
                  _schedule();
                },
                child: ConstrainedBox(
                  constraints: const BoxConstraints(
                    minWidth: 48,
                    minHeight: 48,
                  ),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: Space.m),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        for (int i = 0; i < widget.items.length; i++)
                          AnimatedContainer(
                            duration: const Duration(milliseconds: 180),
                            width: i == _selected ? 17 : 6,
                            height: 6,
                            margin: const EdgeInsets.symmetric(horizontal: 4),
                            decoration: BoxDecoration(
                              borderRadius: BorderRadius.circular(6),
                              color: i == _selected
                                  ? HomeColors.lime
                                  : HomeColors.secondary.withValues(alpha: .5),
                            ),
                          ),
                        if (_paused)
                          const Icon(
                            Icons.play_arrow,
                            size: 16,
                            color: HomeColors.secondary,
                          ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class _PromotionTile extends StatelessWidget {
  const _PromotionTile(this.item, this.open);
  final Promotion item;
  final VoidCallback open;
  @override
  Widget build(BuildContext context) {
    final t = AppLocalizations.of(context);
    final cta = item.action == PromoAction.product
        ? t.homeShop
        : t.homeDiscover;
    return Semantics(
      button: true,
      excludeSemantics: true,
      onTap: open,
      label: [
        if (item.sponsored) t.homeSponsored,
        item.title,
        item.highlight,
        cta,
      ].join(', '),
      child: Material(
        color: HomeColors.ink,
        child: InkWell(
          onTap: open,
          child: Stack(
            fit: StackFit.expand,
            children: [
              FractionallySizedBox(
                alignment: Alignment.centerRight,
                widthFactor: item.imageWidth,
                child: Image.asset(
                  item.image,
                  fit: BoxFit.cover,
                  alignment: Alignment(0, item.focusY),
                ),
              ),
              DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    colors: [
                      HomeColors.ink.withValues(
                        alpha: item.imageWidth < 1 ? 1 : .94,
                      ),
                      HomeColors.ink.withValues(alpha: .58),
                      HomeColors.ink.withValues(alpha: 0),
                    ],
                    stops: item.imageWidth < 1
                        ? [1 - item.imageWidth, .52, .68]
                        : const [0, .32, .64],
                  ),
                ),
              ),
              Align(
                alignment: Alignment.centerLeft,
                child: FractionallySizedBox(
                  widthFactor: .49,
                  heightFactor: .80,
                  child: Padding(
                    padding: const EdgeInsets.only(left: 20),
                    child: FittedBox(
                      fit: BoxFit.contain,
                      alignment: Alignment.centerLeft,
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (item.sponsored)
                            Text(
                              t.homeSponsored,
                              style: const TextStyle(
                                color: HomeColors.primary,
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          const SizedBox(height: 8),
                          Transform(
                            transform: Matrix4.skewX(-.19)
                              ..scaleByDouble(.82, 1, 1, 1),
                            alignment: Alignment.centerLeft,
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                for (final line in [item.title, item.highlight])
                                  Text(
                                    line,
                                    style: TextStyle(
                                      fontWeight: FontWeight.w900,
                                      letterSpacing: -1.6,
                                      fontSize: 42,
                                      shadows: [
                                        Shadow(
                                          color: line == item.title
                                              ? HomeColors.primary
                                              : HomeColors.lime,
                                          offset: const Offset(1.8, 0),
                                        ),
                                      ],
                                      height: .99,
                                      color: line == item.title
                                          ? HomeColors.primary
                                          : HomeColors.lime,
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 12),
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                cta,
                                style: const TextStyle(
                                  fontWeight: FontWeight.w700,
                                  fontSize: 15,
                                  color: HomeColors.primary,
                                  decoration: TextDecoration.underline,
                                  decorationColor: HomeColors.primary,
                                ),
                              ),
                              const SizedBox(width: 4),
                              const Icon(
                                Icons.north_east,
                                size: 16,
                                color: HomeColors.primary,
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
