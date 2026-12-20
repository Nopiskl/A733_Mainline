# Source only in a test shell on the A7A, keeping the R9 desktop unchanged.
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export LD_LIBRARY_PATH=/usr/lib/aarch64-linux-gnu
export VK_DRIVER_FILES=/usr/share/vulkan/icd.d/powervr_mesa_icd.json
export PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1
export __EGL_VENDOR_LIBRARY_FILENAMES=/usr/share/glvnd/egl_vendor.d/50_mesa.json
export LIBGL_DRIVERS_PATH=/usr/lib/aarch64-linux-gnu/dri
export MESA_LOADER_DRIVER_OVERRIDE=zink
export GALLIUM_DRIVER=zink
