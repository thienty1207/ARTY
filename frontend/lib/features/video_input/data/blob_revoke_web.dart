import 'dart:js_interop';

@JS('URL.revokeObjectURL')
external void _revokeObjectURL(String url);

/// Frees the browser memory behind a `blob:` URL. Call only through `BlobUrlOwner`.
void revokeObjectUrl(String url) => _revokeObjectURL(url);
