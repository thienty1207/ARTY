import 'dart:js_interop';
import 'dart:js_interop_unsafe';

import 'package:arty/features/video_input/data/flow_history_port.dart';

FlowHistory? createFlowHistory() => _BrowserFlowHistory();

extension type _History(JSObject _) implements JSObject {
  external JSObject? get state;
  external void pushState(JSAny? data, String unused);
  external void go(int delta);
}

@JS('window.history')
external _History get _history;

@JS('window.addEventListener')
external void _addEventListener(String type, JSFunction listener);

@JS('window.removeEventListener')
external void _removeEventListener(String type, JSFunction listener);

@JS('Object.assign')
external JSObject _assign(JSObject target, JSObject? first, JSObject second);

const _key = 'artyFlowStep';

class _BrowserFlowHistory implements FlowHistory {
  @override
  int get depth {
    final value = _history.state?[_key];
    return value.isA<JSNumber>() ? (value! as JSNumber).toDartInt : 0;
  }

  @override
  void push(int step) {
    // A copy of the entry the router wrote, so that going back to it restores the same route.
    final state = _assign(
      JSObject(),
      _history.state,
      JSObject()..[_key] = step.toJS,
    );
    _history.pushState(state, '');
  }

  @override
  void go(int delta) => _history.go(delta);

  @override
  void Function() listen(void Function(int step) onStep) {
    final listener = ((JSAny? _) => onStep(depth)).toJS;
    _addEventListener('popstate', listener);
    return () => _removeEventListener('popstate', listener);
  }
}
