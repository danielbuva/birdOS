/* Host-only synthetic canvas. No physical board contract is asserted. */
#include "../../../launcher/bird-device-contract.h"
#undef BIRD_DEVICE_FB_HEIGHT
#undef BIRD_DEVICE_FB_MAPPING_BYTES
#define BIRD_DEVICE_FB_HEIGHT 720U
#define BIRD_DEVICE_FB_MAPPING_BYTES 2073600U
