/// Who may revoke which `blob:` URL on the web.
///
/// `image_picker_for_web` turns the chosen file into an object URL that stays allocated until
/// someone revokes it. ARTY revokes only the URLs it was handed by its own picker adapter
/// ([adopt]), and only when nobody uses them any more: the clip holds one reference and each open
/// player holds another ([retain]). A URL ARTY never adopted is never touched.
///
/// Pure Dart: the platform call is injected, so the rules are tested without a browser. The
/// counters exist for the evidence report (URLs created, revoked, still alive).
class BlobUrlOwner {
  BlobUrlOwner({required this._revoke});

  final void Function(String url) _revoke;
  final Map<String, int> _holds = {};

  int _adopted = 0;
  int _revoked = 0;

  /// URLs ARTY took ownership of since the app started.
  int get adopted => _adopted;

  /// URLs ARTY revoked since the app started.
  int get revoked => _revoked;

  /// URLs ARTY owns and that are still allocated.
  int get live => _holds.length;

  bool owns(String url) => _holds.containsKey(url);

  /// ARTY's picker received [url] from the plugin: from now on the clip holds it.
  void adopt(String url) {
    if (!url.startsWith('blob:')) return;
    if (_holds.containsKey(url)) {
      _holds[url] = _holds[url]! + 1;
      return;
    }
    _holds[url] = 1;
    _adopted++;
  }

  /// Another user (a player) needs [url] to stay valid. Ignored for URLs ARTY does not own.
  void retain(String url) {
    final holds = _holds[url];
    if (holds != null) _holds[url] = holds + 1;
  }

  /// One user is done with [url]. The last one revokes it. Ignored for URLs ARTY does not own.
  void release(String url) {
    final holds = _holds[url];
    if (holds == null) return;
    if (holds > 1) {
      _holds[url] = holds - 1;
      return;
    }
    _holds.remove(url);
    _revoked++;
    _revoke(url);
  }
}
