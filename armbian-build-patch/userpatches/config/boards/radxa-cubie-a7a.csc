# Opt in only for the local A7A Plasma image.
if [[ ${A7A_KDE:-no} == yes && ${BRANCH:-} == edge && ${RELEASE:-} == trixie ]]; then
    HAS_VIDEO_OUTPUT=yes
fi

# The KDE extension already installs the CPUFreq loader in modules-load.d.
if [[ ${A7A_KDE:-no} != yes ]]; then
    MODULES_EDGE="${MODULES_EDGE:-${MODULES:-}} sun50i_cpufreq_nvmem"
fi
