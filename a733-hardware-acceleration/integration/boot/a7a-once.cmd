# R9 distro_bootcmd visits /boot.scr before /boot/extlinux/extlinux.conf.
# Only remove the test flag from the same card. Never change persistent env.
if test "${devtype}" = "mmc"; then
    if test "${distro_bootpart}" = "3"; then
        if fatload mmc ${devnum}:1 ${loadaddr} /a7atry.flg 8; then
            if fatrm mmc ${devnum}:1 /a7atry.flg; then
                if fatload mmc ${devnum}:1 ${loadaddr} /config.txt 8; then
                    if test -e mmc ${devnum}:1 /a7atry.flg; then
                        echo A733 trial cancelled - flag still present
                    else
                        echo A733 one-shot GPU trial - next boot returns to R9
                        sysboot mmc ${devnum}:3 any ${pxefile_addr_r} /boot/a733-7.3.8-a733-gpu1/trial.conf
                    fi
                fi
            fi
        fi
    fi
fi
