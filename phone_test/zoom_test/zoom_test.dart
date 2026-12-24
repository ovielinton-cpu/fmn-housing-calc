// Two fingers on lists of the same kind as in the app: a sheet that scrolls both ways, words that wrap, one long page.
import 'package:flutter/gestures.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:zoomtest/zoom_view.dart';

const phone = Size(400, 700);
Map<String, double>? told;
final tapped = <String>[];

Widget sheet({double zoom = 1, double least = 0.5, int presses = 0}) => Directionality(
    textDirection: TextDirection.ltr,
    child: MediaQuery(
        data: const MediaQueryData(gestureSettings: DeviceGestureSettings(touchSlop: 8)),
        child: Center(
            child: SizedBox(
                width: phone.width,
                height: phone.height,
                child: ZoomView(
                    zoom: zoom,
                    presses: presses,
                    least: least,
                    onZoom: (s) => told = s,
                    child: CustomScrollView(scrollDirection: Axis.horizontal, slivers: [
                      SliverToBoxAdapter(
                          child: SizedBox(
                              width: 1200,
                              child: Column(children: [
                                const SizedBox(height: 28),
                                Expanded(
                                    child: ListView.builder(
                                        itemCount: 100,
                                        itemExtent: 36,
                                        itemBuilder: (c, i) => GestureDetector(
                                            onTapUp: (d) => tapped.add("$i:${(d.localPosition.dx / 100).floor()}"),
                                            behavior: HitTestBehavior.opaque,
                                            child: Text("row $i"))))
                              ])))
                    ]))))));

Widget words({double zoom = 1}) => Directionality(
    textDirection: TextDirection.ltr,
    child: MediaQuery(
        data: const MediaQueryData(gestureSettings: DeviceGestureSettings(touchSlop: 8)),
        child: Center(
            child: SizedBox(
                width: phone.width,
                height: phone.height,
                child: ZoomView(
                    zoom: zoom,
                    wraps: true,
                    onZoom: (s) => told = s,
                    child: ListView(children: [for (var i = 0; i < 60; i++) Text("Paragraph $i ${"some words that go on " * 12}", key: ValueKey(i))]))))));

ScrollPosition list(WidgetTester t, Axis axis) => t.stateList<ScrollableState>(find.byType(Scrollable)).firstWhere((s) => s.position.axis == axis).position;

Future<void> pinch(WidgetTester t, Offset a, Offset b, Offset a2, Offset b2, {int steps = 12, Duration? late}) async {
  final one = await t.startGesture(a, pointer: 11);
  if (late != null) await t.pump(late);
  final two = await t.startGesture(b, pointer: 12);
  await t.pump(const Duration(milliseconds: 16));
  for (var i = 1; i <= steps; i++) {
    await one.moveTo(Offset.lerp(a, a2, i / steps)!);
    await two.moveTo(Offset.lerp(b, b2, i / steps)!);
    await t.pump(const Duration(milliseconds: 16));
  }
  await one.up();
  await t.pump(const Duration(milliseconds: 8));
  await two.up();
  await t.pumpAndSettle();
}

void main() {
  setUp(() {
    told = null;
    tapped.clear();
  });
  final state = find.byType(ZoomView);
  double zoomOf(WidgetTester t) => t.state<ZoomViewState>(state).zoom;

  testWidgets("both fingers move apart: twice as large, the place under them stays", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet());
    list(t, Axis.vertical).jumpTo(720);
    await t.pump();
    final at = t.getTopLeft(state) + const Offset(200, 388); // row 30 is there: (388 - 28 + 720) / 36
    expect(t.getRect(find.text("row 30")).contains(Offset(t.getTopLeft(state).dx + 5, at.dy)), isTrue);
    await pinch(t, at + const Offset(0, -50), at + const Offset(0, 50), at + const Offset(0, -100), at + const Offset(0, 100));
    expect(zoomOf(t), closeTo(2, 0.02));
    final row = t.getRect(find.text("row 30"));
    expect(row.top <= at.dy + 1 && row.top + 72 >= at.dy - 1, isTrue, reason: "row 30 at $row, fingers at $at");
    expect(told!["zoom"], closeTo(2, 0.02));
    expect(told!["tall"], closeTo(350 - 28, 1));
    expect(told!["down"], closeTo(list(t, Axis.vertical).pixels, 0.01));
    expect(tapped, isEmpty);
  });

  testWidgets("only one finger moves, up and down: still larger, and the list doesn't run away", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet());
    list(t, Axis.vertical).jumpTo(1000);
    await t.pump();
    final at = t.getTopLeft(state) + const Offset(200, 300);
    await pinch(t, at + const Offset(0, 60), at + const Offset(0, -60), at + const Offset(0, 60), at + const Offset(0, -240), late: const Duration(milliseconds: 90));
    expect(zoomOf(t), closeTo(2.5, 0.03));
  });

  testWidgets("fingers together: smaller, never under the least", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet());
    final at = t.getTopLeft(state) + const Offset(200, 300);
    await pinch(t, at + const Offset(-150, -100), at + const Offset(150, 100), at + const Offset(-15, -10), at + const Offset(15, 10));
    expect(zoomOf(t), 0.5);
    expect(list(t, Axis.vertical).pixels, 0);
    expect(list(t, Axis.horizontal).pixels, 0);
    expect(t.getRect(find.text("row 0")).top, closeTo(t.getTopLeft(state).dy + 14, 0.5));
    // and the last rows can still be reached, not more
    list(t, Axis.vertical).jumpTo(list(t, Axis.vertical).maxScrollExtent);
    await t.pump();
    expect(find.text("row 99"), findsOneWidget);
  });

  testWidgets("larger at the end of the sheet stays inside it", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet(zoom: 2));
    list(t, Axis.vertical).jumpTo(list(t, Axis.vertical).maxScrollExtent);
    list(t, Axis.horizontal).jumpTo(list(t, Axis.horizontal).maxScrollExtent);
    await t.pump();
    final at = t.getTopLeft(state) + const Offset(200, 300);
    await pinch(t, at + const Offset(0, -150), at + const Offset(0, 150), at + const Offset(0, -75), at + const Offset(0, 75));
    expect(zoomOf(t), 1.0); // close to the usual size: exactly that
    for (final a in Axis.values) {
      expect(list(t, a).pixels <= list(t, a).maxScrollExtent + 0.01 && list(t, a).pixels >= 0, isTrue, reason: "$a ${list(t, a)}");
    }
    expect(find.text("row 99"), findsOneWidget);
  });

  testWidgets("one finger scrolls and taps as before, also when it is large", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet(zoom: 2));
    final corner = t.getTopLeft(state);
    await t.tapAt(corner + const Offset(210, 2 * (28 + 36 * 3 + 10)));
    await t.pump();
    expect(tapped, ["3:1"]);
    await t.dragFrom(corner + const Offset(200, 500), const Offset(0, -200));
    await t.pumpAndSettle();
    expect(list(t, Axis.vertical).pixels, inInclusiveRange(90, 101));
    await t.dragFrom(corner + const Offset(300, 500), const Offset(-200, 0));
    await t.pumpAndSettle();
    expect(list(t, Axis.horizontal).pixels, inInclusiveRange(90, 101));
    expect(zoomOf(t), 2);
    expect(told, isNull);
  });

  testWidgets("a button: larger around the middle, and Python hears it", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet());
    list(t, Axis.vertical).jumpTo(720);
    await t.pump();
    await t.pumpWidget(sheet(zoom: 1.6, presses: 1));
    await t.pumpAndSettle();
    expect(zoomOf(t), 1.6);
    expect(told!["zoom"], 1.6);
    expect(list(t, Axis.vertical).pixels, closeTo(720 + 350 - 350 / 1.6, 0.5));
    await t.pumpWidget(sheet(zoom: 1, presses: 2));
    await t.pumpAndSettle();
    expect(list(t, Axis.vertical).pixels, closeTo(720, 0.5));
  });

  testWidgets("what Python heard earlier never moves the file back", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet());
    final at = t.getTopLeft(state) + const Offset(200, 300);
    await pinch(t, at + const Offset(0, -50), at + const Offset(0, 50), at + const Offset(0, -100), at + const Offset(0, 100));
    expect(zoomOf(t), closeTo(2, 0.02));
    told = null;
    await t.pumpWidget(sheet(zoom: 1.5));
    await t.pumpAndSettle();
    expect(zoomOf(t), closeTo(2, 0.02));
    expect(told, isNull);
    await t.pumpWidget(sheet(zoom: 1.5, presses: 1)); // the button
    await t.pumpAndSettle();
    expect(zoomOf(t), 1.5);
  });

  testWidgets("words that wrap: written again for the width, the paragraph under the fingers stays", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(words());
    list(t, Axis.vertical).jumpTo(900);
    await t.pump();
    final at = t.getTopLeft(state) + const Offset(200, 350);
    int under() => [for (var i = 0; i < 60; i++) if (find.byKey(ValueKey(i)).evaluate().isNotEmpty && t.getRect(find.byKey(ValueKey(i))).inflate(0.5).contains(at)) i].first;
    final before = under();
    await pinch(t, at + const Offset(-60, -40), at + const Offset(60, 40), at + const Offset(-105, -70), at + const Offset(105, 70));
    expect(zoomOf(t), closeTo(1.75, 0.02));
    expect(under(), before);
    final box = t.getRect(find.byKey(ValueKey(before)));
    expect(box.left, closeTo(t.getTopLeft(state).dx, 0.5));
    expect(box.width, closeTo(400, 0.5)); // as wide as the screen: nothing to push from side to side
    expect(told!["zoom"], closeTo(1.75, 0.02));
    await pinch(t, at + const Offset(-105, -70), at + const Offset(105, 70), at + const Offset(-60, -40), at + const Offset(60, 40));
    expect(zoomOf(t), 1.0);
    expect(under(), before);
    list(t, Axis.vertical).jumpTo(3000);
    await t.pump();
    final far = under();
    await pinch(t, at + const Offset(-40, -30), at + const Offset(40, 30), at + const Offset(-120, -90), at + const Offset(120, 90));
    expect(zoomOf(t), closeTo(3, 0.03));
    expect(under(), far);
    expect(told!["down"], closeTo(list(t, Axis.vertical).pixels, 0.01));
    const lower = Offset(0, 120);
    await pinch(t, at + const Offset(-120, -90), at + const Offset(120, 90), at + const Offset(-80, -60) + lower, at + const Offset(80, 60) + lower);
    expect(zoomOf(t), closeTo(2, 0.03));
    final moved = t.getRect(find.byKey(ValueKey(far)));
    expect(moved.inflate(1).contains(at + lower), isTrue, reason: "$moved, fingers at ${at + lower}");
  });

  testWidgets("a scroll that is under way isn't disturbed by a second finger", (t) async {
    t.view.physicalSize = const Size(800, 800); t.view.devicePixelRatio = 1;
    await t.pumpWidget(sheet());
    final at = t.getTopLeft(state) + const Offset(200, 500);
    final one = await t.startGesture(at, pointer: 21);
    for (var i = 1; i <= 6; i++) {
      await one.moveTo(at + Offset(0, -20.0 * i));
      await t.pump(const Duration(milliseconds: 16));
    }
    final two = await t.startGesture(at + const Offset(80, -300), pointer: 22);
    await t.pump(const Duration(milliseconds: 16));
    await one.moveTo(at + const Offset(0, -160));
    await t.pump(const Duration(milliseconds: 16));
    await two.up();
    await one.up();
    await t.pumpAndSettle();
    expect(zoomOf(t), 1);
    expect(list(t, Axis.vertical).pixels, inInclusiveRange(90, 160));
    // and afterwards two fingers work again
    await pinch(t, at + const Offset(0, -50), at + const Offset(0, 50), at + const Offset(0, -100), at + const Offset(0, 100));
    expect(zoomOf(t), closeTo(2, 0.02));
  });
}
