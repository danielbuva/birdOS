# Insert before the upstream overlay builder's first mkdir. With no
# additions both consumers can point at the immutable module tree directly.
base=$SYSTEM_OVERLAYS_DIR/base/lib
if [ -d "$base/modules/$KVER" ] && [ -d "$base/firmware" ] &&
   [ ! -e "$RUNTIME_DIR" ] && [ ! -L "$RUNTIME_DIR" ]; then
    additions=no
    for item in "$OVERLAY_CONFIG_DIR"/*.conf "$USER_FIRMWARE_DIR"/*; do
        if [ -e "$item" ] || [ -L "$item" ]; then additions=yes; break; fi
    done
    if [ "$additions" = no ] && ln -s "$base" "$RUNTIME_DIR"; then exit 0; fi
fi
