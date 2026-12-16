// The only file the rest of the app imports from the preview feature. Everything here is
// behind `kPreviewEnabled` (= kDebugMode), so a release build contains none of it.
import 'package:arty/core/preview/preview_config.dart';
import 'package:arty/features/preview/preview_routes.dart';
import 'package:arty/features/preview/preview_strings.dart';
import 'package:arty/features/preview/preview_toolbar.dart';
import 'package:device_preview/device_preview.dart';
import 'package:flutter/foundation.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

export 'package:arty/features/preview/preview_routes.dart'
    show kPreviewGalleryPath;

/// Starts Device Preview in debug builds only. In release this does nothing.
void enableDevicePreview() {
  if (kPreviewEnabled) {
    DevicePreview.enable(enabled: kDebugMode);
  }
}

List<RouteBase> previewRoutes() =>
    kPreviewEnabled ? buildPreviewRoutes() : const <RouteBase>[];

Widget wrapWithPreviewToolbar(Widget child, GoRouter router) =>
    kPreviewEnabled ? PreviewToolbarHost(router: router, child: child) : child;

/// The "open the gallery" button for the home screen. Debug builds only; release gets an empty box.
Widget previewGalleryLink(BuildContext context) => kPreviewEnabled
    ? FilledButton.icon(
        onPressed: () => context.go(kPreviewGalleryPath),
        icon: const Icon(Icons.dashboard_customize_outlined),
        label: Text(PreviewStrings.of(context).galleryLink),
      )
    : const SizedBox.shrink();
