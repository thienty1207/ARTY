/// What is asked of the picture itself, and the colours of a shirt: `TorsoPatch` of
/// subject_select.py, from the same positions.
///
/// NumPy adds the squares and products in floating point; here they are whole numbers, so these
/// results may differ from Python's in their last bits. Only the comparison with a threshold is used.
library;

import 'dart:math' as math;
import 'dart:typed_data';

import 'arithmetic.dart';
import 'bodies.dart';
import 'regions.dart';

/// The frame that is held now, on the native side (ADR-033). Neither answer is judged there.
abstract interface class FrameEyes {
  /// The poses in each of [regions], in their order, with shares of the whole picture.
  Future<List<List<Pose>>> look(List<Region> regions);

  /// Red, green and blue at each position of [xy] (x, y, x, y, ...).
  Future<Uint8List> colours(Int32List xy);
}

Int32List _grid(List<int> rows, List<int> columns) => Int32List.fromList([
  for (final y in rows)
    for (final x in columns) ...[x, y],
]);

/// The colours between shoulders and hips, compared with those of the last confirmed frames. A
/// shirt with a pattern or a colour is compared by normalised correlation, a plain white, grey or
/// black one by its mean colour, and a plain one is never the same as another by correlation alone.
class TorsoPatch {
  TorsoPatch(this._eyes, this._size);

  static const _rows = 16;
  static const _columns = 8;
  static const _values = _rows * _columns * 3;

  /// Body lengths; the height is that from shoulder to hip.
  static const _width = 0.12;
  static const _height = 0.288;

  /// Body lengths that the patch may lie beside the place of the last one, because the model's
  /// hips and shoulders are not exact.
  static const _shifts = [-0.06, -0.03, 0.0, 0.03, 0.06];

  /// The least correlation with one of the confirmed frames.
  static const _minMatch = 0.6;

  /// A torso whose colours lie closer than this to one grey has neither a pattern nor a colour to
  /// correlate: as a share of its brightness, or in steps of 0 to 255 for a dark one.
  static const _plain = 0.35;
  static const _plainDark = 25.0;

  /// How far the mean red, green or blue of a plain torso may be from that of a confirmed frame.
  static const _maxShade = 40.0;

  /// Confirmed frames that count: an arm or a fold spoils one of them, seldom all.
  static const _shirts = 4;

  final FrameEyes _eyes;
  final PictureSize _size;
  List<_Patch> _worn = const [];

  Int32List _positions(Readable body, double right, double down) {
    final (:x, :y) = body.position;
    final tall = body.height;
    return _grid(
      [
        for (final at in evenly(-0.5, 0.5, _rows))
          (y + (at * _height + down) * tall).toInt().clamp(0, _size.height - 1),
      ],
      [
        for (final at in evenly(-0.5, 0.5, _columns))
          (x + (at * _width + right) * tall).toInt().clamp(0, _size.width - 1),
      ],
    );
  }

  Future<void> remember(Readable body) async {
    final now = _Patch(await _eyes.colours(_positions(body, 0, 0)));
    _worn = [..._worn.skip(math.max(0, _worn.length + 1 - _shirts)), now];
  }

  /// Every shifted patch is asked for at once: one call to the native side instead of 26.
  Future<bool> isSame(Readable body) async {
    final colours = await _eyes.colours(
      Int32List.fromList([
        for (final right in _shifts)
          for (final down in _shifts) ..._positions(body, right, down),
      ]),
    );
    final patches = [
      for (var at = 0; at < colours.length; at += _values)
        _Patch(Uint8List.sublistView(colours, at, at + _values)),
    ];
    final now = patches[patches.length ~/ 2]; // not shifted
    final worn = <_Patch>[];
    for (final was in _worn) {
      if (now.isPlain || was.isPlain) {
        if (now.shadeFrom(was) > _maxShade) continue;
        if (now.isPlain && was.isPlain) return true;
      }
      worn.add(was);
    }
    return worn.any(
      (was) => patches.any((patch) => patch.correlation(was) >= _minMatch),
    );
  }
}

class _Patch {
  _Patch(this._colours) {
    for (final (i, value) in _colours.indexed) {
      _sums[i % 3] += value;
      _squares += value * value;
    }
  }

  final Uint8List _colours;
  final List<int> _sums = [0, 0, 0];
  int _squares = 0;

  int get _count => _colours.length;
  int get _sum => _sums[0] + _sums[1] + _sums[2];

  /// The variance times the square of the count: a whole number.
  int get _spread => _count * _squares - _sum * _sum;

  bool get isPlain =>
      math.sqrt(_spread) / _count <
      math.max(TorsoPatch._plainDark, TorsoPatch._plain * (_sum / _count));

  double shadeFrom(_Patch other) {
    var most = 0;
    for (var i = 0; i < 3; i++) {
      most = math.max(most, (_sums[i] - other._sums[i]).abs());
    }
    return most / (_count / 3);
  }

  /// 0 when one of the two has a single value everywhere.
  double correlation(_Patch other) {
    if (_spread == 0 || other._spread == 0) return 0;
    var products = 0;
    for (var i = 0; i < _count; i++) {
      products += _colours[i] * other._colours[i];
    }
    return (_count * products - _sum * other._sum) /
        (math.sqrt(_spread) * math.sqrt(other._spread));
  }
}
