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

# Home: five apps across on the phone, and no names under the bottom row.
H = os.path.join(dst, 'lib/src/launcher')
geo = os.path.join(H, 'home_grid_geometry.dart')
rep(geo, "    this.gap = HomeGridLayout.gridGap,\n    double? bottomRowTop,",
         "    this.gap = HomeGridLayout.gridGap,\n    double? columnGap,\n    double? bottomRowTop,")
rep(geo, "  }) : bottomRowTop = bottomRowTop ??",
         "  }) : columnGap = columnGap ?? gap,\n       bottomRowTop = bottomRowTop ??")
# Icons keep their size: the space between columns shrinks instead. Cells
# keep the height four columns give them, so home keeps its rows.
rep(geo, """    final columns = HomeGridLayout.columnsForViewport(width);
    const gap = HomeGridLayout.gridGap;
    final tileWidth = (width - gap * (columns - 1)) / columns;
""", """    final stockColumns = HomeGridLayout.columnsForViewport(width);
    const gap = HomeGridLayout.gridGap;
    final phone = stockColumns == 4 && size.width < size.height;
    final columns = phone ? 5 : stockColumns;
    final columnGap = phone ? 9.0 : gap;
    final tileWidth = (width - columnGap * (columns - 1)) / columns;
    final stockTileWidth = (width - gap * (stockColumns - 1)) / stockColumns;
""")
rep(geo, "final phoneHeight = tileWidth / HomeTileMetrics.cellAspectRatio;",
         "final phoneHeight = stockTileWidth / HomeTileMetrics.cellAspectRatio;")
rep(geo, "      inset: inset,\n      orientation: size.width > size.height",
         "      inset: inset,\n      columnGap: columnGap,\n      orientation: size.width > size.height")
rep(geo, "  final double gap;\n", "  final double gap;\n\n  /// The space between columns; [gap] is the space between rows.\n  final double columnGap;\n")
rep(geo, "double get stepX => tileSize.width + gap;", "double get stepX => tileSize.width + columnGap;")
rep(geo, "inset * 2 + columns * tileSize.width + (columns - 1) * gap;",
         "inset * 2 + columns * tileSize.width + (columns - 1) * columnGap;")
rep(geo, "colSpan * tileSize.width + (colSpan - 1) * gap,",
         "colSpan * tileSize.width + (colSpan - 1) * columnGap,")
rep(geo, "(point.dx - inset + gap / 2) / stepX", "(point.dx - inset + columnGap / 2) / stepX")
rep(geo, "      other.gap == gap &&\n", "      other.gap == gap &&\n      other.columnGap == columnGap &&\n")
rep(geo, "    orientation,\n    gap,\n", "    orientation,\n    gap,\n    columnGap,\n")
# The clock spans four columns at most: one that wide is centered over five.
rep(geo, """  Rect itemRect(int index, HomeGridItem item) =>
      rectAt(index, colSpan: item.colSpan, rowSpan: item.rowSpan);
""", """  Rect itemRect(int index, HomeGridItem item) {
    final rect = rectAt(index, colSpan: item.colSpan, rowSpan: item.rowSpan);
    final centered =
        item.type == HomeGridItemType.clock &&
        columns == 5 &&
        item.colSpan == 4 &&
        index % columns == 0;
    return centered ? rect.translate(stepX / 2, 0) : rect;
  }
""")
# The app drawer keeps its four columns.
rep(os.path.join(H, 'home_surface.dart'), "                    columns: _geometry!.columns,",
    "                    columns: _geometry!.columns == 5 ? 4 : _geometry!.columns,")
page = os.path.join(H, 'widgets/home_grid_page.dart')
rep(page, "              index: index,\n              isThumbnail: isThumbnail,",
          "              index: index,\n              showLabel: !geometry.inBottomRow(index),\n              isThumbnail: isThumbnail,")
rep(page, "    this.inFolder = false,\n", "    this.inFolder = false,\n    this.showLabel = true,\n")
rep(page, "  final bool inFolder;\n", "  final bool inFolder;\n  final bool showLabel;\n")
rep(page, "              iconHidden: look.iconHidden,\n",
          "              iconHidden: look.iconHidden,\n              showLabel: widget.showLabel,\n")
tiles = os.path.join(H, 'widgets/home_tiles.dart')
rep(tiles, "    this.allowMerge = true,\n", "    this.allowMerge = true,\n    this.showLabel = true,\n")
rep(tiles, "  final bool allowMerge;\n", "  final bool allowMerge;\n  final bool showLabel;\n")
rep(tiles, "        allowMerge: allowMerge,\n", "        allowMerge: allowMerge,\n        showLabel: showLabel,\n")
tile = os.path.join(H, 'widgets/home_app_tile.dart')
rep(tile, "    this.allowMerge = true,\n", "    this.allowMerge = true,\n    this.showLabel = true,\n")
rep(tile, "  final bool allowMerge;\n", "  final bool allowMerge;\n\n  /// Whether its name shows; screen readers always get it.\n  final bool showLabel;\n")
rep(tile, "              child: Text(\n                name,\n", "              child: Text(\n                showLabel ? name : '',\n")
print('prepared', dst)
