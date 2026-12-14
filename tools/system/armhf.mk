# Only the AArch32 client ABI goes into /usr/lib32. Keep the normal SDK
# layout while cross-linking. Runtime plugins must resolve in their own ABI.
MESA3D_CONF_OPTS += -Ddri-search-path=/usr/lib32/dri -Dgbm-backends-path=/usr/lib32/gbm
ALSA_LIB_CONF_OPTS += --with-plugindir=/usr/lib32/alsa-lib

define PIPEWIRE_BIRD_PLUGIN_PATHS
	$(SED) "s@'MODULEDIR', modules_install_dir@'MODULEDIR', '/usr/lib32' / pipewire_name@;s@'PLUGINDIR', spa_plugindir@'PLUGINDIR', '/usr/lib32' / spa_name@" $(@D)/meson.build
endef
PIPEWIRE_POST_PATCH_HOOKS += PIPEWIRE_BIRD_PLUGIN_PATHS
