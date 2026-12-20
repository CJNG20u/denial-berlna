part of 'lock_screen_layer.dart';

/// berlna: Android-style shortcuts in the lock screen's bottom corners. The
/// flashlight toggles while locked; the camera asks for the unlock and opens
/// once the session is unlocked (Denial shows only the calls app over the
/// lock screen).
class _LockShortcuts extends ConsumerWidget {
  const _LockShortcuts({required this.onUnlockRequested});

  final VoidCallback onUnlockRequested;

  static const _cameraBinary = '/usr/lib/denial-apps/camera';

  void _openCameraAfterUnlock(BuildContext context, WidgetRef ref) {
    final container = ProviderScope.containerOf(context, listen: false);
    late final ProviderSubscription<bool> subscription;
    Timer? expiry;
    subscription = container.listen<bool>(
      referenceShellProvider.select((shell) => shell.locked),
      (previous, locked) {
        if (locked) return;
        expiry?.cancel();
        subscription.close();
        container.read(denialBridgeProvider).launchApplication(<String>[
          _cameraBinary,
        ]);
      },
    );
    expiry = Timer(const Duration(seconds: 60), subscription.close);
    onUnlockRequested();
  }

  static const _torchPath = '/sys/class/leds/white:flash';

  /// deniald drops flashlight writes while the session is locked, so the
  /// shell writes the LED itself (its user may: the video group) and asks
  /// the service to read the LED back, which it answers while locked.
  void _toggleTorch(WidgetRef ref, FlashlightState flashlight) {
    try {
      final brightness = File('$_torchPath/brightness');
      final max =
          int.tryParse(File('$_torchPath/max_brightness').readAsStringSync().trim()) ??
          255;
      final on = (int.tryParse(brightness.readAsStringSync().trim()) ?? 0) > 0;
      final level = flashlight.level.clamp(0.05, 1.0);
      brightness.writeAsStringSync(on ? '0' : '${(level * max).round().clamp(1, max)}');
    } on FileSystemException {
      ref.read(flashlightProvider.notifier).toggle();
    }
    ref.invalidate(flashlightProvider);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final flashlight = ref.watch(flashlightProvider);
    return SafeArea(
      minimum: const EdgeInsets.fromLTRB(32, 0, 32, 40),
      child: Align(
        alignment: Alignment.bottomCenter,
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            _LockShortcutButton(
              icon: flashlight.on
                  ? Icons.flashlight_on_rounded
                  : Icons.flashlight_off_rounded,
              active: flashlight.on,
              enabled: flashlight.available,
              onTap: () => _toggleTorch(ref, flashlight),
            ),
            _LockShortcutButton(
              icon: Icons.photo_camera_rounded,
              active: false,
              enabled: true,
              onTap: () => _openCameraAfterUnlock(context, ref),
            ),
          ],
        ),
      ),
    );
  }
}

class _LockShortcutButton extends StatelessWidget {
  const _LockShortcutButton({
    required this.icon,
    required this.active,
    required this.enabled,
    required this.onTap,
  });

  final IconData icon;
  final bool active;
  final bool enabled;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: enabled
          ? () {
              HapticFeedback.lightImpact();
              onTap();
            }
          : null,
      child: Opacity(
        opacity: enabled ? 1.0 : 0.4,
        child: ClipOval(
          child: BackdropFilter(
            filter: ImageFilter.blur(sigmaX: 18, sigmaY: 18),
            child: Container(
              width: 56,
              height: 56,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: active
                    ? const Color(0xE6FFFFFF)
                    : const Color(0x33FFFFFF),
              ),
              child: Icon(
                icon,
                size: 26,
                color: active
                    ? const Color(0xFF111111)
                    : const Color(0xFFFFFFFF),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
