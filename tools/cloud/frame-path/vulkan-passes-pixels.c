/* SPDX-License-Identifier: GPL-2.0-or-later
 * For the Vulkan driver: does a picture come out the same whether it is drawn in one pass or in several that load
 * color and depth again? Random scenes of 16 draws, big and small triangles, some through the camera, in a part of a larger image, some behind a scissor.
 * In every second scene the depth is cleared in a pass of its own, and in every second one the later passes have a render area smaller than the image.
 * The control draws the same scene in one pass twice.
 *    for s in vulkan-passes.vert vulkan-passes.frag vulkan-passes-holes.frag; do glslangValidator -V --vn $(echo $s | tr .- __) -o $s.h $s; done
 *    aarch64-linux-gnu-gcc -O2 -I. vulkan-passes-pixels.c -o passes -lvulkan
 *    ./passes [SCENES] [FIRST]       leaves with 1 if a picture is wrong, 2 if a control is
 * LEAVE_OUT adds up what the scenes do without: 1 shaders with holes, 2 small scissors, 4 scissors around everything, 8 floors and walls,
 * 16 triangles from behind the camera, 32 large ones on the screen, 64 small ones, 128 the cleared depth of its own, 256 more than one draw a pass,
 * 512 any pass but the last, 1024 render areas smaller than the image. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>
#include "vulkan-passes.vert.h"
#include "vulkan-passes.frag.h"
#include "vulkan-passes-holes.frag.h"
#define VK(x) do { VkResult r_ = (x); if (r_) { printf("stopped: %s: %d\n", #x, r_); exit(3); } } while (0)

enum { DRAWS = 16, CORNERS = 18, MOST = 1024 * 1024 * 4 };
static const struct { int w, h, part_w, part_h; } sizes[] = {{384, 480, 384, 224}, {384, 224, 384, 224}, {640, 480, 640, 448}, {720, 480, 640, 480}, {1024, 1024, 512, 256}, {480, 272, 480, 272}, {512, 512, 480, 272}, {256, 256, 200, 100}};
static const struct { VkFormat f; const char *name; VkImageAspectFlags as; } formats[] = {{VK_FORMAT_X8_D24_UNORM_PACK32, "24", 2}, {VK_FORMAT_D24_UNORM_S8_UINT, "24 and stencil", 6}, {VK_FORMAT_D16_UNORM, "16", 2}, {VK_FORMAT_D32_SFLOAT, "32", 2}};
enum { SIZES = sizeof sizes / sizeof *sizes, FORMATS = sizeof formats / sizeof *formats };
static VkPhysicalDevice pd; static VkDevice d; static VkQueue q; static VkCommandBuffer cb; static VkFence fence; static VkPipelineLayout layout;
static VkImage image[SIZES][FORMATS][2]; static VkImageView view[SIZES][FORMATS][2]; static VkPipeline pipe[FORMATS][2];
static VkBuffer points, seen; static float (*corners)[CORNERS][4]; static uint8_t *pixels;
static unsigned state, without;

static unsigned any(void) { state ^= state << 13; state ^= state >> 17; return state ^= state << 5; }
static float between(float a, float b) { return a + (b - a) * (any() % 65536 / 65535.f); }

static VkDeviceMemory memory(VkMemoryRequirements r, VkMemoryPropertyFlags want)
{
   VkPhysicalDeviceMemoryProperties p; vkGetPhysicalDeviceMemoryProperties(pd, &p);
   for (uint32_t i = 0; i < p.memoryTypeCount; i++)
      if (r.memoryTypeBits & 1u << i && (p.memoryTypes[i].propertyFlags & want) == want) {
         VkMemoryAllocateInfo a = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = r.size, .memoryTypeIndex = i}; VkDeviceMemory m;
         VK(vkAllocateMemory(d, &a, NULL, &m)); return m;
      }
   puts("stopped: no memory type"); exit(3);
}
static VkBuffer buffer(VkDeviceSize size, VkBufferUsageFlags use, void *at)
{
   VkBufferCreateInfo c = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = size, .usage = use}; VkBuffer b; VkMemoryRequirements r;
   VK(vkCreateBuffer(d, &c, NULL, &b)); vkGetBufferMemoryRequirements(d, b, &r);
   VkDeviceMemory m = memory(r, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
   VK(vkBindBufferMemory(d, b, m, 0)); VK(vkMapMemory(d, m, 0, VK_WHOLE_SIZE, 0, at)); return b;
}
static void make(int s, int f, int depth)
{
   VkFormat format = depth ? formats[f].f : VK_FORMAT_R8G8B8A8_UNORM; VkMemoryRequirements r;
   VkImageCreateInfo c = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = format, .extent = {sizes[s].w, sizes[s].h, 1}, .mipLevels = 1, .arrayLayers = 1, .samples = 1,
      .usage = depth ? VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT : VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT};
   VK(vkCreateImage(d, &c, NULL, &image[s][f][depth])); vkGetImageMemoryRequirements(d, image[s][f][depth], &r); VK(vkBindImageMemory(d, image[s][f][depth], memory(r, 0), 0));
   VkImageViewCreateInfo v = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = image[s][f][depth], .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format, .subresourceRange = {depth ? formats[f].as : VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
   VK(vkCreateImageView(d, &v, NULL, &view[s][f][depth]));
}
static VkPipeline pipeline(int f, int holes)
{
   VkShaderModuleCreateInfo mi[2] = {{VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = sizeof vulkan_passes_vert, .pCode = vulkan_passes_vert}, {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = holes ? sizeof vulkan_passes_holes_frag : sizeof vulkan_passes_frag, .pCode = holes ? vulkan_passes_holes_frag : vulkan_passes_frag}};
   VkPipelineShaderStageCreateInfo st[2];
   for (int i = 0; i < 2; i++) { st[i] = (VkPipelineShaderStageCreateInfo){VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = i ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT, .pName = "main"}; VK(vkCreateShaderModule(d, &mi[i], NULL, &st[i].module)); }
   VkVertexInputBindingDescription bi = {0, 16, VK_VERTEX_INPUT_RATE_VERTEX}; VkVertexInputAttributeDescription at = {0, 0, VK_FORMAT_R32G32B32A32_SFLOAT, 0};
   VkPipelineVertexInputStateCreateInfo vi = {VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO, .vertexBindingDescriptionCount = 1, .pVertexBindingDescriptions = &bi, .vertexAttributeDescriptionCount = 1, .pVertexAttributeDescriptions = &at};
   VkPipelineInputAssemblyStateCreateInfo ia = {VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
   VkPipelineViewportStateCreateInfo vp = {VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1, .scissorCount = 1};
   VkPipelineRasterizationStateCreateInfo rs = {VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .lineWidth = 1};
   VkPipelineMultisampleStateCreateInfo ms = {VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = 1};
   VkPipelineDepthStencilStateCreateInfo ds = {VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO, .depthTestEnable = 1, .depthWriteEnable = 1, .depthCompareOp = VK_COMPARE_OP_LESS};
   VkPipelineColorBlendAttachmentState ba = {.colorWriteMask = 15};
   VkPipelineColorBlendStateCreateInfo bl = {VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1, .pAttachments = &ba};
   VkDynamicState dy[2] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR}; VkPipelineDynamicStateCreateInfo dn = {VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO, .dynamicStateCount = 2, .pDynamicStates = dy};
   VkFormat cf = VK_FORMAT_R8G8B8A8_UNORM;
   VkPipelineRenderingCreateInfo ri = {VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO, .colorAttachmentCount = 1, .pColorAttachmentFormats = &cf, .depthAttachmentFormat = formats[f].f, .stencilAttachmentFormat = formats[f].as & VK_IMAGE_ASPECT_STENCIL_BIT ? formats[f].f : 0};
   VkGraphicsPipelineCreateInfo g = {VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, &ri, .stageCount = 2, .pStages = st, .pVertexInputState = &vi, .pInputAssemblyState = &ia, .pViewportState = &vp, .pRasterizationState = &rs, .pMultisampleState = &ms, .pDepthStencilState = &ds, .pColorBlendState = &bl, .pDynamicState = &dn, .layout = layout};
   VkPipeline p; VK(vkCreateGraphicsPipelines(d, NULL, 1, &g, NULL, &p)); return p;
}
static void barrier(void)
{
   VkMemoryBarrier b = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT, .dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT};
   vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 1, &b, 0, NULL, 0, NULL);
}
static void begin(int s, int f, int color, int load, int w, int h)
{
   VkAttachmentLoadOp op = load ? VK_ATTACHMENT_LOAD_OP_LOAD : VK_ATTACHMENT_LOAD_OP_CLEAR; VkRenderingAttachmentInfo a[2];
   for (int i = 0; i < 2; i++) a[i] = (VkRenderingAttachmentInfo){VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO, .imageView = view[s][f][i], .imageLayout = VK_IMAGE_LAYOUT_GENERAL, .loadOp = op, .storeOp = VK_ATTACHMENT_STORE_OP_STORE};
   a[0].clearValue.color = (VkClearColorValue){{.2f, .2f, .2f, 1}}; a[1].clearValue.depthStencil = (VkClearDepthStencilValue){1, 0};
   VkRenderingInfo r = {VK_STRUCTURE_TYPE_RENDERING_INFO, .renderArea = {{0, 0}, {w, h}}, .layerCount = 1, .colorAttachmentCount = color, .pColorAttachments = a, .pDepthAttachment = &a[1], .pStencilAttachment = formats[f].as & VK_IMAGE_ASPECT_STENCIL_BIT ? &a[1] : NULL};
   vkCmdBeginRendering(cb, &r);
}
static void picture(unsigned seed, int s, int f, int away, uint8_t *to)
{
   int w = sizes[s].part_w, h = sizes[s].part_h; state = seed;
   int whole = any() % 2 && !(without & 4), last = any() % DRAWS, own = any() % 2 && !(without & 128), small = any() % 2 && !(without & 1024);
   int aw = small ? w : sizes[s].w, ah = small ? h : sizes[s].h;
   VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT}; VK(vkBeginCommandBuffer(cb, &bi));
   for (int i = 0; i < 2; i++) {
      VkImageMemoryBarrier m = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT, .dstAccessMask = VK_ACCESS_MEMORY_WRITE_BIT, .newLayout = VK_IMAGE_LAYOUT_GENERAL, .image = image[s][f][i], .subresourceRange = {i ? formats[f].as : VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
      vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, NULL, 0, NULL, 1, &m);
   }
   begin(s, f, 1, 0, sizes[s].w, sizes[s].h);
   if (own && away) {
      vkCmdEndRendering(cb); barrier(); begin(s, f, 0, 0, sizes[s].w, sizes[s].h); vkCmdEndRendering(cb); barrier();
      begin(s, f, 1, 1, aw, ah);
   }
   VkViewport vp = {0, 0, w, h, 0, 1}; vkCmdSetViewport(cb, 0, 1, &vp); VkDeviceSize zero = 0; vkCmdBindVertexBuffers(cb, 0, 1, &points, &zero);
   for (int n = 0; n < DRAWS; n++) {
      int kind = any() % 4, cut = any() % 4 == 0 && !(without & 2), go = any() % 3 == 0, x = any() % (w / 2), y = any() % (h / 2);
      float cx = between(-1, 1), cy = between(-1, 1), z = between(1, 30), c[4] = {between(0, 1), between(0, 1), between(0, 1), 1}, tilt = between(-.5f, .5f);
      while (without >> kind & 8) kind = (kind + 1) % 4;
      if (without & 256) go = 1;
      if (without & 512) go = n == last;
      for (int k = 0; k < CORNERS; k++) {
         float p[4];
         if (kind == 0) {          /* a floor or a wall, from behind the camera to far away */
            float u = k % 3 == 1 ? 40 : -40, v = k % 3 == 2 ? 40 : -40;
            if (k / 3 & 1) u = -u, v = -v;
            p[0] = u; p[1] = n & 1 ? 1 + tilt * u : -1 - tilt * u; p[2] = v + z; p[3] = p[2];
            if (n & 2) { float t = p[0]; p[0] = p[1]; p[1] = t; }
         } else if (kind == 1) {   /* anything, a corner may lie behind the camera */
            p[0] = between(-50, 50); p[1] = between(-50, 50); p[2] = between(-10, 40); p[3] = p[2];
         } else {                  /* things on the screen, large and small */
            float t = kind == 2 ? 1.2f : .15f;
            p[2] = z + between(-.8f, .8f); p[3] = p[2]; p[0] = (cx + between(-t, t)) * p[3]; p[1] = (cy + between(-t, t)) * p[3];
         }
         p[2] -= .5f;              /* nearest visible depth: half a unit before the camera */
         memcpy(corners[n][k], p, sizeof p);
      }
      if (away && go) { vkCmdEndRendering(cb); barrier(); begin(s, f, 1, 1, aw, ah); }
      VkRect2D sc = cut ? (VkRect2D){{x, y}, {w / 2, h / 2}} : whole ? (VkRect2D){{0, 0}, {w, h}} : (VkRect2D){{0, 0}, {sizes[s].w, sizes[s].h}}; vkCmdSetScissor(cb, 0, 1, &sc);
      vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, pipe[f][n % 5 == 4 && !(without & 1)]);
      vkCmdPushConstants(cb, layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof c, c); vkCmdDraw(cb, kind == 0 ? 6 : CORNERS, 1, n * CORNERS, 0);
   }
   vkCmdEndRendering(cb); barrier();
   VkBufferImageCopy copy = {.imageSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, .imageExtent = {sizes[s].w, sizes[s].h, 1}};
   vkCmdCopyImageToBuffer(cb, image[s][f][0], VK_IMAGE_LAYOUT_GENERAL, seen, 1, &copy);
   VkMemoryBarrier host = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, .srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
   vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &host, 0, NULL, 0, NULL); VK(vkEndCommandBuffer(cb));
   VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cb}; VK(vkQueueSubmit(q, 1, &si, fence)); VK(vkWaitForFences(d, 1, &fence, 1, 5000000000ull)); VK(vkResetFences(d, 1, &fence));
   memcpy(to, pixels, sizes[s].w * sizes[s].h * 4);
}

int main(int argc, char **argv)
{
   static uint8_t control[MOST], again[MOST], got[MOST]; static int bad[SIZES][FORMATS], pics[SIZES][FORMATS], scene[SIZES][FORMATS], off[SIZES][FORMATS];
   int scenes = argc > 1 ? atoi(argv[1]) : 640, first = argc > 2 ? atoi(argv[2]) : 1, wrong = 0, spoiled = 0, kinds = 0, all = 0; without = getenv("LEAVE_OUT") ? atoi(getenv("LEAVE_OUT")) : 0;
   if ((without & 120) == 120) { puts("stopped: nothing left to draw"); return 3; }
   VkInstance inst; VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO, .apiVersion = VK_API_VERSION_1_3}; VkInstanceCreateInfo ii = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &ai};
   VK(vkCreateInstance(&ii, NULL, &inst)); uint32_t one = 1; if (vkEnumeratePhysicalDevices(inst, &one, &pd) < 0 || !one) { puts("stopped: no device"); return 3; }
   VkPhysicalDeviceProperties pp; vkGetPhysicalDeviceProperties(pd, &pp); printf("%s\n", pp.deviceName);
   float pri = 1; VkDeviceQueueCreateInfo qi = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1, .pQueuePriorities = &pri}; VkPhysicalDeviceVulkan13Features ft = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES, .dynamicRendering = 1};
   VkDeviceCreateInfo di = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, &ft, .queueCreateInfoCount = 1, .pQueueCreateInfos = &qi}; VK(vkCreateDevice(pd, &di, NULL, &d)); vkGetDeviceQueue(d, 0, 0, &q);
   VkCommandPool pool; VkCommandPoolCreateInfo pc = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT}; VK(vkCreateCommandPool(d, &pc, NULL, &pool));
   VkCommandBufferAllocateInfo ca = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool, .commandBufferCount = 1}; VK(vkAllocateCommandBuffers(d, &ca, &cb)); VkFenceCreateInfo fc = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}; VK(vkCreateFence(d, &fc, NULL, &fence));
   VkPushConstantRange pr = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, 16}; VkPipelineLayoutCreateInfo li = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .pushConstantRangeCount = 1, .pPushConstantRanges = &pr}; VK(vkCreatePipelineLayout(d, &li, NULL, &layout));
   points = buffer(DRAWS * sizeof *corners, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT, &corners); seen = buffer(MOST, VK_BUFFER_USAGE_TRANSFER_DST_BIT, &pixels);
   for (int f = 0; f < FORMATS; f++) {
      VkFormatProperties fp; vkGetPhysicalDeviceFormatProperties(pd, formats[f].f, &fp); if (!(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT)) continue;
      for (int h = 0; h < 2; h++) pipe[f][h] = pipeline(f, h);
      for (int s = 0; s < SIZES; s++) for (int i = 0; i < 2; i++) make(s, f, i);
   }
   for (int n = first; n < first + scenes; n++) {
      int s = n % SIZES, f = n / SIZES % FORMATS, count = 0, bytes = sizes[s].w * sizes[s].h * 4; unsigned seed = n * 2654435761u | 1; if (!pipe[f][0]) continue;
      picture(seed, s, f, 0, control); picture(seed, s, f, 0, again); picture(seed, s, f, 1, got); off[s][f] += memcmp(control, again, bytes) != 0;
      for (int i = 0; i < bytes; i += 4) count += memcmp(got + i, control + i, 4) != 0;
      if (count && !bad[s][f]) scene[s][f] = n;
      bad[s][f] += count; pics[s][f] += count > 0; all += count > 0;
   }
   for (int s = 0; s < SIZES; s++) for (int f = 0; f < FORMATS; f++) if (pipe[f][0]) {
      printf("%dx%d of %dx%d, depth %s: %d wrong pixels in %d scenes, first %d, control %d%s\n", sizes[s].part_w, sizes[s].part_h, sizes[s].w, sizes[s].h, formats[f].name, bad[s][f], pics[s][f], scene[s][f], off[s][f], bad[s][f] ? "  WRONG" : "");
      kinds++; wrong += bad[s][f] > 0; spoiled += off[s][f] > 0;
   }
   printf("COMPLETE %d kinds, %d wrong, %d of %d scenes wrong, %d controls wrong\n", kinds, wrong, all, scenes, spoiled); return spoiled ? 2 : wrong != 0;
}
