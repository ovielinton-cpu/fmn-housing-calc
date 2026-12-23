
// ---------------------------------------------------------------------------------------------
// Naira Finance Hub: a purple opening screen, instead of a white page, until the first page of the
// app is there (Python needs a few seconds to start). Added by build_tools/prepare.py.
// ---------------------------------------------------------------------------------------------
final ValueNotifier<bool> firstPageDrawn = ValueNotifier<bool>(false);

/// Sees every part of a page just before it is drawn. The first text means the app is there.
class FirstPageWatcher extends FletExtension {
  @override
  Widget? createWidget(Key? key, Control control) {
    if (!firstPageDrawn.value && control.type == "Text") {
      WidgetsBinding.instance.addPostFrameCallback((_) => firstPageDrawn.value = true);
    }
    return null;
  }
}

class WithOpeningScreen extends StatelessWidget {
  final Widget child;

  const WithOpeningScreen({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    return Directionality(
      textDirection: TextDirection.ltr,
      child: Stack(fit: StackFit.expand, children: [
        child,
        ValueListenableBuilder<bool>(
            valueListenable: firstPageDrawn,
            builder: (context, drawn, _) => drawn ? const SizedBox.shrink() : const BlankScreen()),
      ]),
    );
  }
}

/// Looks the same as the loading page that main.py shows next, so nothing jumps.
class BlankScreen extends StatelessWidget {
  const BlankScreen({
    super.key,
  });

  @override
  Widget build(BuildContext context) {
    final logo = File(path.join(assetsDir, "logo_small.jpg"));
    SystemChrome.setSystemUIOverlayStyle(SystemUiOverlayStyle.light); // white icons in the status bar
    return Directionality(
      textDirection: TextDirection.ltr,
      child: ColoredBox(
        color: const Color(0xFF4B0082),
        child: Center(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            SizedBox(
                width: 110,
                height: 110,
                child: assetsDir.isNotEmpty && logo.existsSync()
                    ? ClipRRect(borderRadius: BorderRadius.circular(24), child: Image.file(logo, fit: BoxFit.cover))
                    : null),
            const SizedBox(height: 14),
            const Text("Naira Finance Hub",
                style: TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.bold, decoration: TextDecoration.none)),
            const SizedBox(height: 14),
            const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 3, color: Color(0xFFFFD700))),
          ]),
        ),
      ),
    );
  }
}
