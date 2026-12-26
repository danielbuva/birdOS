# compose.sh's mesa_counted: Mesa built from counts of real drawing (docs/MESA_COUNTED.md) and
# linked as one program. The counts lie beside the objects that they belong to.
# What no count reached is built for speed too, not for size. The three "no" keep code from being
# copied for cases that the counts don't ask for: 1.9 MB less code, as fast.
MESA3D_COUNTED = -mno-outline-atomics -fprofile-partial-training -Wmissing-profile \
	-Wno-error=coverage-mismatch \
	-ffunction-sections -fno-ipa-cp-clone -fno-unroll-loops -fno-tracer
MESA3D_CFLAGS += $(MESA3D_COUNTED)
MESA3D_CXXFLAGS = $(TARGET_CXXFLAGS) $(MESA3D_COUNTED)
MESA3D_LDFLAGS = $(TARGET_LDFLAGS) -ffunction-sections
MESA3D_CONF_OPTS += -Db_pgo=use -Db_lto=true -Db_lto_threads=4
define MESA3D_COUNTS
	tar -xJf /recipe/mesa-counts.tar.xz -C $(@D)/buildroot-build
endef
MESA3D_POST_CONFIGURE_HOOKS += MESA3D_COUNTS
# Thousands of lines when the counts don't fit, so they go to a file, and the build stops there.
define MESA3D_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(MESA3D_NINJA_ENV) $(NINJA) $(NINJA_OPTS) $(MESA3D_NINJA_OPTS) \
		-C $(@D)/buildroot-build >$(@D)/counts.log 2>&1 || { tail -n 60 $(@D)/counts.log; exit 1; }
	sh /recipe/mesa-counts-check.sh $(@D)/counts.log
endef

$(eval $(meson-package))
