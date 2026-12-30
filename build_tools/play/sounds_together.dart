
// ---------------------------------------------------------------------------------------------
// Linton Finance Hub: in this version of Flet every sound that starts stops the others for good, so the
// music of the Ajo draw was gone after the first click. Here every sound tells Android, before it is
// loaded, that the others may go on. (Newer versions of Flet do the same.)
// Added by build_tools/prepare.py.
// ---------------------------------------------------------------------------------------------
class SoundsTogether extends FletExtension {
  @override
  FletService? createService(Control control) {
    if (control.type != "Audio") return null;
    final sound = AudioService(control: control);
    sound.player.setAudioContext(AudioContextConfig(focus: AudioContextConfigFocus.duckOthers).build());
    return sound;
  }
}
