// Prints a QR code for a URL in the terminal. Used by scripts/preview.ps1; nothing is saved.
// Usage: dart run tool/lan_qr.dart http://<lan-address>:8080
import 'dart:io';

import 'package:qr/qr.dart';

void main(List<String> args) {
  if (args.length != 1) {
    stderr.writeln('usage: dart run tool/lan_qr.dart <url>');
    return;
  }
  final image = QrImage(
    QrCode(
      payload: QrPayload.fromString(args.single),
      errorCorrectLevel: QrErrorCorrectLevel.medium,
    ),
  );
  const quiet = 2;
  final size = image.moduleCount + quiet * 2;
  bool dark(int row, int col) {
    final r = row - quiet, c = col - quiet;
    return r >= 0 &&
        c >= 0 &&
        r < image.moduleCount &&
        c < image.moduleCount &&
        image.isDark(r, c);
  }

  // Two module rows per text line with half-block characters; white background.
  final buffer = StringBuffer();
  for (var row = 0; row < size; row += 2) {
    for (var col = 0; col < size; col++) {
      final top = dark(row, col);
      final bottom = row + 1 < size && dark(row + 1, col);
      buffer.write(
        top && bottom
            ? ' '
            : top
            ? '\u2584'
            : bottom
            ? '\u2580'
            : '\u2588',
      );
    }
    buffer.writeln();
  }
  stdout.write(buffer);
}
