import 'package:arty/app.dart';
import 'package:arty/features/preview/preview_entry.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  // DevicePreview.enable(enabled: kDebugMode), compiled out of release builds.
  enableDevicePreview();
  runApp(const ProviderScope(child: ArtyApp()));
}
