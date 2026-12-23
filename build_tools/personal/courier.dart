
// ---------------------------------------------------------------------------------------------
// Naira Finance Hub: in this version of Flet, Python runs inside the app, and every tap used to wait
// until Python was free for a moment. While Python was busy (reading bank SMS after you came back,
// for example), the whole screen stood still, and Android could say the app isn't responding.
// Now a helper on a line of its own hands everything over, in the same order; the screen never waits.
// If the helper can't start, everything goes the old way. Added by build_tools/prepare.py.
// ---------------------------------------------------------------------------------------------
class _Courier {
  _Courier._(int port, this._oldWay) {
    _start(port);
  }

  static final Map<int, _Courier> _all = {};
  factory _Courier.to(int port, void Function(Uint8List) oldWay) => _all.putIfAbsent(port, () => _Courier._(port, oldWay));

  final void Function(Uint8List) _oldWay;
  final List<Uint8List> _early = [];
  SendPort? _door;
  bool _broken = false;

  Future<void> _start(int port) async {
    try {
      final ready = ReceivePort();
      final trouble = ReceivePort();
      trouble.listen((_) => _giveUp());
      await Isolate.spawn(_work, <Object>[ready.sendPort, port], debugName: "courier", onError: trouble.sendPort);
      final door = await ready.first as SendPort;
      if (_broken) return;
      _early.forEach(door.send);
      _early.clear();
      _door = door;
    } catch (_) {
      _giveUp();
    }
  }

  void _giveUp() {
    if (_broken) return;
    _broken = true;
    _door = null;
    _early.forEach(_oldWay);
    _early.clear();
  }

  /// Takes the packet along; false when it has to go the old way.
  bool take(Uint8List packet) {
    if (_broken) return false;
    final door = _door;
    if (door == null) {
      _early.add(packet);
    } else {
      door.send(packet);
    }
    return true;
  }

  static void _work(List<Object> args) {
    final door = ReceivePort();
    final port = args[1] as int;
    final python = DartBridge.instance;
    final waiting = Queue<Uint8List>();
    Timer? again;

    bool deliver(Uint8List packet) {
      final room = malloc<Uint8>(packet.isEmpty ? 1 : packet.length);
      try {
        room.asTypedList(packet.length).setAll(0, packet);
        return python.enqueueMessage(port, room, packet.length) == 0;
      } finally {
        malloc.free(room);
      }
    }

    void empty() {
      while (waiting.isNotEmpty && deliver(waiting.first)) {
        waiting.removeFirst();
      }
      if (waiting.isEmpty) {
        again?.cancel();
        again = null;
      } else {
        // Python is still starting: try again in a moment.
        again ??= Timer.periodic(const Duration(milliseconds: 50), (_) => empty());
      }
    }

    door.listen((packet) {
      waiting.add(packet as Uint8List);
      empty();
    });
    (args[0] as SendPort).send(door.sendPort);
  }
}
