# Source in Fish. No command runs until the owner calls a function.
# Each invocation requires prior independent review and owner approval.
function berlna_sample --argument-names transport label
    if test (count $argv) -ne 2; or test -z "$transport"; or not string match -qr '^[AB][0-9]*$' -- "$label"
        echo 'Usage: berlna_sample TRANSPORT A or B or A2' >&2
        return 2
    end
    set -l folder (mktemp -d "$HOME/berlna-thermal.XXXXXXXX"); or return 1
    echo "Private capture $folder/$label.txt"
    adb -s "$transport" shell '
        [ "$(getprop ro.product.device)" = berlna ] || { echo "STOP unexpected device"; exit 1; }
        date -u
        cat /proc/uptime
        seen=" "
        count=0
        for z in /sys/class/thermal/thermal_zone*; do
            name=$(cat "$z/type") || { echo "STOP zone type unavailable"; exit 1; }
            case "$name" in
                chg_therm|msm_therm|quiet_therm|xo-therm-usr) ;;
                *) continue ;;
            esac
            case "$seen" in *" $name "*) echo "STOP duplicate $name"; exit 1 ;; esac
            seen="$seen$name "
            count=$((count+1))
            mode=unknown
            if [ -e "$z/mode" ]; then
                mode=$(cat "$z/mode") || exit 1
                [ "$mode" = enabled ] || { echo "STOP $name $mode"; exit 1; }
            fi
            t=$(cat "$z/temp") || { echo "STOP unavailable $name"; exit 1; }
            echo "$name mode=$mode raw=$t"
            case "$t" in [1-9][0-9][0-9][0-9][0-9]) ;; *) echo "STOP invalid"; exit 1 ;; esac
            [ "$t" -ge 10240 ] && [ "$t" -le 40960 ] || { echo "STOP outside entry range"; exit 1; }
        done
        [ "$count" -eq 4 ] || { echo "STOP missing thermal zone"; exit 1; }
        for p in /sys/class/power_supply/*; do
            for key in type online usb_type status capacity temp current_now voltage_now; do
                [ -e "$p/$key" ] || continue
                v=$(cat "$p/$key") || { echo "STOP inaccessible ${p##*/}/$key"; exit 1; }
                echo "${p##*/}/$key=$v"
            done
        done
        dumpsys battery | grep -E "powered:|status:|level:|temperature:|voltage:" || exit 1
        cat /proc/uptime
    ' 2>&1 | tee "$folder/$label.txt"
    set -l results $pipestatus
    test "$results[1]" = 0; and test "$results[2]" = 0
end

function berlna_gpio2 --argument-names transport
    if test (count $argv) -ne 1; or test -z "$transport"
        echo 'Usage: berlna_gpio2 TRANSPORT' >&2
        return 2
    end
    adb -s "$transport" shell '
        [ "$(getprop ro.product.device)" = berlna ] || exit 1
        expected=/soc/qcom,spmi@c440000/qcom,pm7325b@3/pinctrl@8800
        driver=/sys/bus/platform/drivers/qcom-spmi-gpio
        candidates=0
        hidden=0
        for d in "$driver"/* /sys/bus/platform/devices/*; do
            [ -d "$d" ] || continue
            [ "${d##*/}" != module ] || continue
            # Read the symlink itself. Android may hide its destination.
            node=$(readlink "$d/of_node" 2>/dev/null)
            if [ "${d%/*}" != "$driver" ]; then
                [ ! -d "$driver/${d##*/}" ] || continue
                case "$node" in
                    *"$expected") ;;
                    *)
                        bound=$(readlink "$d/driver" 2>/dev/null) || continue
                        [ "${bound##*/}" = qcom-spmi-gpio ] || continue
                        ;;
                esac
            fi
            candidates=$((candidates+1))
            case "$node" in
                *"$expected") ;;
                *)
                    # Reading uevent returns metadata. Never write to it.
                    meta=$(cat "$d/uevent" 2>/dev/null) || {
                        hidden=$((hidden+1))
                        continue
                    }
                    printf "%s\n" "$meta" | grep -Fxq "OF_FULLNAME=$expected" || continue
                    printf "%s\n" "$meta" | grep -Eq "^OF_COMPATIBLE_[0-9]+=qcom,pm7325b-gpio$" || continue
                    ;;
            esac
            echo "PM7325B SID 3 GPIO controller ${d##*/}"
            for base in /sys/kernel/debug/pinctrl /d/pinctrl; do
                f="$base/${d##*/}/pinconf-groups"
                [ -r "$f" ] || continue
                grep -E "(^|[^[:alnum:]_])gpio2([^[:digit:]]|$)" "$f" || {
                    echo "UNAVAILABLE no readable GPIO2 group"
                    exit 1
                }
                exit 0
            done
            echo "UNAVAILABLE pinconf-groups absent or restricted"
            exit 1
        done
        echo "UNAVAILABLE PM7325B unverified: visible GPIO devices=$candidates unreadable metadata=$hidden"
        exit 1
    '
end
