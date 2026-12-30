
// ---------------------------------------------------------------------------------------------
// Linton Finance Hub: getting the adverts ready starts a whole web browser inside the app, and that
// used to come before the app itself. Now it waits until Home is on the screen. Home asks for its
// first advert a moment later. Added by build_tools/prepare.py.
// ---------------------------------------------------------------------------------------------
class AdvertsLater extends FletExtension {
  Timer? _timer;

  @override
  Widget? createWidget(Key? key, Control control) {
    // The first "Stack" is Home: the opening page and the pages for a new user have none.
    if (_timer == null && (control.type == "Stack" || control.type == "BannerAd")) {
      _timer = Timer(Duration(milliseconds: control.type == "Stack" ? 2500 : 0),
          () => flet_ads.Extension().ensureInitialized());
    }
    return control.type == "BannerAd" ? OneAdvert(key: ValueKey("advert ${control.id}"), control: control) : null;
  }
}
