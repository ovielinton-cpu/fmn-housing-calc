
// ---------------------------------------------------------------------------------------------
// Naira Finance Hub: in this version of Flet every sound that starts stops the others for good, so the
// music of the Ajo draw was gone after the first click. Before the first sound is loaded, this tells
// Android that the app's sounds may play together. (Newer versions of Flet do the same.)
// Added by build_tools/prepare.py.
// ---------------------------------------------------------------------------------------------
class SoundsTogether extends FletExtension {
  bool _told = false;

  @override
  FletService? createService(Control control) {
    if (!_told && control.type == "Audio") {
      _told = true;
      AudioPlayer.global.setAudioContext(AudioContextConfig(focus: AudioContextConfigFocus.duckOthers).build());
    }
    return null;
  }
}
