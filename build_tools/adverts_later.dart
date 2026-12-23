
// ---------------------------------------------------------------------------------------------
// Naira Finance Hub: getting the adverts ready starts a whole web browser inside the app, and that
// used to come before the app itself. Now it happens when the first advert is wanted, a few seconds
// after Home is on the screen. Added by build_tools/prepare.py.
// ---------------------------------------------------------------------------------------------
class AdvertsLater extends FletExtension {
  bool _ready = false;

  @override
  Widget? createWidget(Key? key, Control control) {
    if (!_ready && control.type == "BannerAd") {
      _ready = true;
      flet_ads.Extension().ensureInitialized();
    }
    return null;
  }
}
