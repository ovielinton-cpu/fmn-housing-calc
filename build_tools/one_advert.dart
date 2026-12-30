// ---------------------------------------------------------------------------------------------
// Linton Finance Hub: the advert under the buttons. (build_tools/prepare.py puts this file into both apps.)
//
// Flet's own part asks Google for a new advert each time something around it changes while the first one is still on
// its way, and once more right after "none at the moment". Those extra adverts were never shown. And when a newer
// advert didn't come, the one on the screen was thrown away with it.
//
// This one asks once and shows what comes. After a "none" it asks again by itself, with longer and longer pauses, and
// only while the app is on the screen. An advert that is there stays until Google really has a newer one.
// ---------------------------------------------------------------------------------------------
import 'dart:async';
import 'dart:math' as math;

import 'package:flet/flet.dart';
import 'package:flutter/widgets.dart';
import 'package:google_mobile_ads/google_mobile_ads.dart';

class OneAdvert extends StatefulWidget {
  final Control control;

  const OneAdvert({super.key, required this.control});

  @override
  State<OneAdvert> createState() => _OneAdvertState();
}

class _OneAdvertState extends State<OneAdvert> with WidgetsBindingObserver {
  static const List<int> _pauses = [30, 60, 120, 240, 300]; // seconds after the 1st, 2nd, ... "none"

  BannerAd? _ad; // on its way, or on the screen
  bool _here = false;
  int _nones = 0;
  Timer? _pause;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _ask();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _pause?.cancel();
    _ad?.dispose();
    super.dispose();
  }

  /// Back in the app after the pause was over: ask now.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _askIfTime();
  }

  void _askIfTime() {
    final screen = WidgetsBinding.instance.lifecycleState;
    if (mounted && _ad == null && !(_pause?.isActive ?? false) && (screen == null || screen == AppLifecycleState.resumed)) _ask();
  }

  void _ask() {
    final ad = BannerAd(
      adUnitId: widget.control.getString("unit_id")!,
      size: AdSize.banner,
      request: const AdRequest(),
      listener: BannerAdListener(onAdLoaded: _came, onAdFailedToLoad: _none),
    );
    _ad = ad;
    ad.load();
  }

  void _came(Ad ad) {
    if (!mounted || !identical(ad, _ad) || _here) return; // (a newer advert in the same place needs nothing here)
    _nones = 0;
    setState(() => _here = true);
    widget.control.triggerEvent("load");
  }

  void _none(Ad ad, LoadAdError why) {
    if (!mounted || !identical(ad, _ad) || _here) return;
    ad.dispose();
    _ad = null;
    _pause = Timer(Duration(seconds: _pauses[math.min(_nones, _pauses.length - 1)]), _askIfTime);
    _nones++;
    widget.control.triggerEvent("error", "${why.code} ${why.message}");
  }

  @override
  Widget build(BuildContext context) =>
      LayoutControl(control: widget.control, child: _here ? AdWidget(ad: _ad!) : const SizedBox.shrink());
}
