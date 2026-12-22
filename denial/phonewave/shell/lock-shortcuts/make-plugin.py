import os, re, shutil, sys
kit = sys.argv[1]; dst = sys.argv[2]; shortcuts = sys.argv[3]
src = os.path.join(kit, 'runtime/plugins/denial_desktop')
shutil.rmtree(dst, ignore_errors=True)
shutil.copytree(src, dst)
p = os.path.join(dst, 'pubspec.yaml'); s = open(p).read()
s = s.replace('name: denial_desktop', 'name: berlna_desktop', 1)
def absdep(m):
    return 'path: ' + os.path.normpath(os.path.join(src, m.group(1)))
s = re.sub(r'path: (\.\.[^\n]*)', absdep, s)
open(p, 'w').write(s)
for root, _, files in os.walk(os.path.join(dst, 'lib')):
    for f in files:
        if f.endswith('.dart'):
            q = os.path.join(root, f); t = open(q).read()
            if 'package:denial_desktop/' in t:
                open(q, 'w').write(t.replace('package:denial_desktop/', 'package:berlna_desktop/'))
L = os.path.join(dst, 'lib/src/widgets/lock')
shutil.copy(shortcuts, os.path.join(L, 'lock_shortcuts.dart'))
def rep(path, a, b, count=1):
    t = open(path).read()
    assert t.count(a) == count, (path, a[:60], t.count(a))
    open(path, 'w').write(t.replace(a, b))
lay = os.path.join(L, 'lock_screen_layer.dart')
rep(lay, "part 'user_verification_sheet.dart';", "part 'user_verification_sheet.dart';\npart 'lock_shortcuts.dart';")
rep(lay, "import 'dart:math' as math;", "import 'dart:math' as math;\nimport '../../state/reference_shell_controller.dart';")
rep(lay, "    show Directory, File, FileSystemEvent, FileSystemMoveEvent, Platform;",
         "    show Directory, File, FileSystemEvent, FileSystemException, FileSystemMoveEvent, Platform;")
pane = os.path.join(L, 'lock_screen_pane.dart')
rep(pane, """                        child: _LockPluginWidgets(phone: !widget.desktop),
                      ),
""", """                        child: _LockPluginWidgets(phone: !widget.desktop),
                      ),
                    if (!widget.desktop && !_authenticationVisible)
                      _AmbientHidden(
                        opacity: _ambientHidden,
                        child: _LockShortcuts(onUnlockRequested: _showAuthentication),
                      ),
""")
rep(pane, "showSystemStatus: lockSettings.showSystemStatus,", "showSystemStatus: false,", count=3)
pin = os.path.join(L, 'lock_pin_stage.dart')
rep(pin, "                            constraints.maxWidth * 0.25,\n                            constraints.maxHeight * 0.11,", "                            constraints.maxWidth * 0.29,\n                            constraints.maxHeight * 0.125,")
rep(pin, ".clamp(64.0, 92.0)", ".clamp(64.0, 112.0)")
rep(pin, "final columnGap = keySize * 0.3;", "final columnGap = keySize * 0.16;")
print('prepared', dst)
