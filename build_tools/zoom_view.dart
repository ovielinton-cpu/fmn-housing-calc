// ---------------------------------------------------------------------------------------------
// Linton Finance Hub: an open file gets larger or smaller with two fingers. (The Python half is
// ZoomView in zoom_view.py; build_tools/prepare.py puts this file into both apps.)
//
// Flet can tell Python about two fingers. But the list under them mostly takes the first finger for
// scrolling, and every step would travel to Python and back. Here the phone does it by itself: two
// fingers always mean larger or smaller, one finger always scrolls or taps, and Python hears how
// large it has become when the fingers leave the screen.
// ---------------------------------------------------------------------------------------------
import 'dart:math' as math;

import 'package:flet/flet.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/widgets.dart';

class ZoomExtension extends FletExtension {
  @override
  Widget? createWidget(Key? key, Control control) =>
      control.type == "ZoomView" ? ZoomViewControl(key: key, control: control) : null;
}

class ZoomViewControl extends StatelessWidget {
  final Control control;

  const ZoomViewControl({super.key, required this.control});

  @override
  Widget build(BuildContext context) {
    return LayoutControl(
      control: control,
      child: ZoomView(
        key: ValueKey(control.id), // the next file starts with a size and a place of its own
        zoom: control.getDouble("zoom", 1.0)!,
        presses: control.getInt("presses", 0)!,
        least: control.getDouble("least", 0.5)!,
        most: control.getDouble("most", 4.0)!,
        wraps: control.getBool("wraps", false)!,
        onZoom: (seen) => control.triggerEvent("zoom", seen),
        child: control.buildWidget("content") ?? const SizedBox.shrink(),
      ),
    );
  }
}

/// Wins as soon as a second finger is down. One finger never wins: that one scrolls or taps.
class TwoFingers extends ScaleGestureRecognizer {
  final Set<int> _down = <int>{};

  TwoFingers({super.debugOwner});

  @override
  void addAllowedPointer(PointerDownEvent event) {
    _down.add(event.pointer);
    super.addAllowedPointer(event);
  }

  @override
  void handleEvent(PointerEvent event) {
    super.handleEvent(event);
    if (event is PointerDownEvent && _down.length == 2) resolve(GestureDisposition.accepted);
    if (event is PointerUpEvent || event is PointerCancelEvent) _down.remove(event.pointer);
  }

  @override
  void resolve(GestureDisposition disposition) {
    if (disposition == GestureDisposition.accepted && _down.length < 2) return;
    super.resolve(disposition);
  }

  @override
  void rejectGesture(int pointer) {
    _down.remove(pointer);
    super.rejectGesture(pointer);
  }
}

/// A list inside the view: where it stood when the fingers came down, and how long it is.
class _Place {
  final ScrollPosition list;
  final double at, seen, length;

  _Place(this.list)
      : at = list.pixels,
        seen = list.viewportDimension,
        length = list.maxScrollExtent + list.viewportDimension;

  bool get down => list.axis == Axis.vertical;
}

class ZoomView extends StatefulWidget {
  final double zoom, least, most;

  /// How often the button was pressed: only then [zoom] is an order. Otherwise it is what Python heard last, and
  /// the fingers may have moved on since.
  final int presses;

  /// Words that fill the width of the screen: they are written again for the new size, so nobody has
  /// to push them from side to side. Without it (a sheet, a printed page) everything keeps its place.
  final bool wraps;
  final void Function(Map<String, double> seen)? onZoom;
  final Widget child;

  const ZoomView(
      {super.key, this.zoom = 1, this.presses = 0, this.least = 0.5, this.most = 4, this.wraps = false, this.onZoom, required this.child});

  @override
  State<ZoomView> createState() => ZoomViewState();
}

class ZoomViewState extends State<ZoomView> {
  late double _zoom = widget.zoom; // how large everything is
  double _from = 1; // how large it was when the fingers came down
  double _stretch = 1; // words that wrap are only stretched until the fingers leave
  Offset _start = Offset.zero, _now = Offset.zero; // the middle between the two fingers
  Size _size = Size.zero;
  bool _busy = false;
  List<_Place> _places = const [];

  double get zoom => _zoom;

  @override
  void didUpdateWidget(ZoomView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.presses != oldWidget.presses) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && !_busy) _byButton(widget.zoom);
      });
    }
  }

  /// The list that scrolls up and down, and the one around it that scrolls sideways.
  List<_Place> _find() {
    final found = <_Place>[];
    var done = false;
    void look(Element e) {
      if (done) return;
      if (e is StatefulElement && e.state is ScrollableState) {
        final list = (e.state as ScrollableState).position;
        if (list.hasPixels && list.hasContentDimensions && list.hasViewportDimension) {
          final place = _Place(list);
          done = place.down;
          if (done || found.isEmpty) found.add(place);
        }
        if (done) return;
      }
      e.visitChildren(look);
    }

    (context as Element).visitChildren(look);
    return done ? found : const [];
  }

  void _byButton(double zoom) {
    _places = _find();
    _from = _zoom;
    _start = _now = _size.center(Offset.zero);
    _set(zoom);
  }

  void _set(double zoom) {
    if (widget.wraps) {
      _write(zoom);
    } else {
      _go(zoom);
      _tell();
    }
  }

  void _begin(ScaleStartDetails d) {
    if (d.pointerCount < 2) return;
    _places = _find();
    _from = _zoom;
    _start = _now = d.localFocalPoint;
    setState(() => _busy = true);
  }

  void _change(ScaleUpdateDetails d) {
    if (!_busy || d.pointerCount < 2) return;
    _now = d.localFocalPoint;
    final zoom = (_from * d.scale).clamp(widget.least, widget.most).toDouble();
    widget.wraps ? setState(() => _stretch = zoom / _from) : _go(zoom);
  }

  void _end(ScaleEndDetails d) {
    if (!_busy) return;
    var zoom = _zoom * _stretch;
    if ((zoom - 1).abs() < 0.06) zoom = 1; // nearly the usual size is the usual size
    _busy = false;
    _set(zoom);
  }

  /// A sheet or a page: what was under the fingers stays under them.
  void _go(double zoom) {
    for (final p in _places) {
      final screen = p.down ? _size.height : _size.width;
      final room = p.seen + screen / zoom - screen / _from;
      final to = p.at + (p.down ? _start.dy : _start.dx) / _from - (p.down ? _now.dy : _now.dx) / zoom;
      p.list.jumpTo(to.clamp(0.0, math.max(0.0, p.length - room)).toDouble());
    }
    setState(() => _zoom = zoom);
  }

  /// Words that wrap: every line is new now. The paragraph that was under the fingers stays there.
  void _write(double zoom) {
    final spot = _paragraphAt(_now.dy); // in the stretched picture, as you see it
    final list = _places.where((p) => p.down).map((p) => p.list).firstOrNull;
    final y = _now.dy;
    setState(() {
      _zoom = zoom;
      _stretch = 1;
    });
    if (spot == null || list == null) {
      _tell();
      return;
    }
    var tries = 8;
    void settle(Duration _) {
      final rows = mounted ? _rows() : null;
      final first = rows?.firstChild, last = rows?.lastChild;
      if (first == null || last == null || _busy || !list.hasContentDimensions) return;
      final box = _paragraph(spot.$1);
      final double way; // how far the paragraph is from the place it had
      if (box != null) {
        way = _top(box) + box.size.height * _zoom * spot.$2 - y;
      } else if (spot.$1 > rows!.indexOf(last)) {
        way = math.max(_top(last) + last.size.height * _zoom - y, 1); // not written yet: go on to it
      } else {
        way = math.min(_top(first) - y, -1);
      }
      list.jumpTo((list.pixels + way / _zoom).clamp(list.minScrollExtent, list.maxScrollExtent).toDouble());
      if (box == null && --tries > 0) {
        WidgetsBinding.instance.addPostFrameCallback(settle);
        WidgetsBinding.instance.ensureVisualUpdate();
      } else {
        _tell();
      }
    }

    WidgetsBinding.instance.addPostFrameCallback(settle);
  }

  RenderSliverMultiBoxAdaptor? _rows() {
    RenderSliverMultiBoxAdaptor? rows;
    void look(RenderObject o) {
      if (rows != null) return;
      o is RenderSliverMultiBoxAdaptor ? rows = o : o.visitChildren(look);
    }

    context.findRenderObject()?.visitChildren(look);
    return rows;
  }

  double _top(RenderBox box) => MatrixUtils.transformPoint(box.getTransformTo(context.findRenderObject()), Offset.zero).dy;

  /// (number of the paragraph at this height, how far down in it)
  (int, double)? _paragraphAt(double y) {
    final rows = _rows();
    if (rows == null) return null;
    for (var box = rows.firstChild; box != null; box = rows.childAfter(box)) {
      final top = _top(box), high = box.size.height * _zoom * _stretch;
      if (y < top + high) return (rows.indexOf(box), high <= 0 ? 0 : ((y - top) / high).clamp(0.0, 1.0).toDouble());
    }
    return null;
  }

  RenderBox? _paragraph(int n) {
    final rows = _rows();
    if (rows == null) return null;
    for (var box = rows.firstChild; box != null; box = rows.childAfter(box)) {
      if (rows.indexOf(box) == n) return box;
    }
    return null;
  }

  void _tell() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final seen = {"zoom": _zoom, "across": 0.0, "down": 0.0, "tall": _size.height / _zoom};
      for (final p in _find()) {
        seen[p.down ? "down" : "across"] = p.at;
        if (p.down) seen["tall"] = p.seen;
      }
      widget.onZoom?.call(seen);
    });
    WidgetsBinding.instance.ensureVisualUpdate();
  }

  @override
  Widget build(BuildContext context) {
    return RawGestureDetector(
      behavior: HitTestBehavior.opaque,
      gestures: <Type, GestureRecognizerFactory>{
        TwoFingers: GestureRecognizerFactoryWithHandlers<TwoFingers>(
            () => TwoFingers(debugOwner: this),
            (TwoFingers two) => two
              ..onStart = _begin
              ..onUpdate = _change
              ..onEnd = _end),
      },
      child: LayoutBuilder(builder: (context, room) {
        _size = room.biggest;
        final wide = _size.width / _zoom, high = _size.height / _zoom;
        return ClipRect(
          child: Stack(fit: StackFit.expand, children: [
            Transform(
              transform: Matrix4.identity()
                ..translateByDouble(_stretch == 1 ? 0 : _now.dx - _start.dx * _stretch,
                    _stretch == 1 ? 0 : _now.dy - _start.dy * _stretch, 0, 1)
                ..scaleByDouble(_stretch, _stretch, 1, 1),
              child: OverflowBox(
                alignment: Alignment.topLeft,
                minWidth: wide,
                maxWidth: wide,
                minHeight: high,
                maxHeight: high,
                child: Transform.scale(
                  scale: _zoom,
                  alignment: Alignment.topLeft,
                  child: RepaintBoundary(child: widget.child),
                ),
              ),
            ),
            if (_busy)
              IgnorePointer(
                child: Align(
                  alignment: const Alignment(0, -0.9),
                  child: DecoratedBox(
                    decoration: BoxDecoration(color: const Color(0xE01B0B2E), borderRadius: BorderRadius.circular(18)),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 7),
                      child: Text("${(_zoom * _stretch * 100).round()}%",
                          style: const TextStyle(color: Color(0xFFFFD54F), fontSize: 17, fontWeight: FontWeight.w800)),
                    ),
                  ),
                ),
              ),
          ]),
        );
      }),
    );
  }
}
