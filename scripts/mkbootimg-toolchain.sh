# Source after lib.sh. Packaging uses the pinned AOSP scripts and stdlib only.
BOOTIMG_SRC="$SRC_DIR/mkbootimg"

check_bootimg_tools() {
	need python3 git sha256sum
	local want have dirty
	want=$(lock_get mkbootimg sha)
	have=$(git -C "$BOOTIMG_SRC" rev-parse HEAD) || die "run scripts/fetch-sources.sh mkbootimg"
	[[ "$have" == "$want" ]] || die "mkbootimg commit mismatch: expected $want, found $have"
	dirty=$(git -C "$BOOTIMG_SRC" status --porcelain --untracked-files=all --ignored)
	[[ -z "$dirty" ]] || die "mkbootimg checkout contains local changes or extra files"
	(
		cd "$BOOTIMG_SRC"
		sha256sum --check --strict --quiet "$REPO_ROOT/scripts/mkbootimg.sha256"
	)
}

run_bootimg_tool() {
	# Isolated stdlib interpreter, with the verified source directory added for
	# AOSP's gki namespace package. Ignore home, PYTHONPATH and site packages.
	python3 -I -S -B -c '
import runpy
import sys
from pathlib import Path

script = Path(sys.argv[1])
sys.path.insert(0, str(script.parent))
sys.argv = sys.argv[1:]
runpy.run_path(str(script), run_name="__main__")
' "$BOOTIMG_SRC/$1.py" "${@:2}"
}
