"""Test builds only: the app writes down how long every picture of the screen took to make (NFH-FRAMES)
and every time the screen stood still (NFH-STALL).   python frames.py main.dart"""
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
a = "  FletDeepLinkingBootstrap.install();\n"
assert s.count(a) == 1, p
s = s.replace(a, a + "  _nfhFrames();\n")
s += r'''

void _nfhFrames() {
  final b = <int>[], r = <int>[];
  var last = DateTime.now().millisecondsSinceEpoch;
  WidgetsBinding.instance.addTimingsCallback((List<FrameTiming> t) {
    for (final f in t) {
      b.add(f.buildDuration.inMicroseconds);
      r.add(f.rasterDuration.inMicroseconds);
    }
  });
  String s(List<int> x) {
    x.sort();
    final sum = x.fold<int>(0, (a, c) => a + c);
    return "${(sum / x.length / 1000).toStringAsFixed(1)} ${(x[(x.length * 9) ~/ 10] / 1000).toStringAsFixed(1)} ${(x.last / 1000).toStringAsFixed(1)}";
  }
  Timer.periodic(const Duration(seconds: 1), (_) {
    if (b.isEmpty) return;
    // ignore: avoid_print
    print("NFH-FRAMES ${b.length} build ${s(b)} raster ${s(r)}");
    b.clear();
    r.clear();
  });
  Timer.periodic(const Duration(milliseconds: 50), (_) {
    final now = DateTime.now().millisecondsSinceEpoch;
    // ignore: avoid_print
    if (now - last > 250) print("NFH-STALL ${now - last}");
    last = now;
  });
}
'''
open(p, "w", encoding="utf-8").write(s)
print("frame counter added to", p)
