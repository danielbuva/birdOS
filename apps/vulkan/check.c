/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What a Vulkan driver gets right, without a window. Prints one line per check.
 * The argument is the last check to run, 1 to 6; 6 also times 4000 draws. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <vulkan/vulkan.h>
#include "heap.frag.h"
#include "heap.vert.h"
#include "math.comp.h"
#include "sub.comp.h"
#include "tri.frag.h"
#include "tri.vert.h"
#define N(a) (sizeof(a) / sizeof *(a))
#define V(x)                                                                                                         \
    do {                                                                                                             \
        VkResult r_ = (x);                                                                                           \
        if (r_) {                                                                                                    \
            printf("FAIL %s:%d %s = %d\n", __FILE__, __LINE__, #x, r_);                                              \
            exit(2);                                                                                                 \
        }                                                                                                            \
    } while (0)
static VkInstance inst;
static VkPhysicalDevice pd;
static VkDevice dev;
static VkQueue q;
static VkCommandPool cp;
static VkPhysicalDeviceMemoryProperties mp;
static VkPhysicalDeviceProperties2 props;
static int bad;
static VkPhysicalDeviceVulkan12Properties p12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_PROPERTIES};
static VkPhysicalDeviceSubgroupProperties sg = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_SUBGROUP_PROPERTIES,
                                                .pNext = &p12};
static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static void say(int ok, const char *w)
{
    printf("%s %s\n", ok ? "ok  " : "BAD ", w);
    bad += !ok;
}
static uint32_t mem(uint32_t bits, VkMemoryPropertyFlags f)
{
    for (uint32_t i = 0; i < mp.memoryTypeCount; i++)
        if (bits >> i & 1 && (mp.memoryTypes[i].propertyFlags & f) == f)
            return i;
    abort();
}
struct buf {
    VkBuffer b;
    VkDeviceMemory m;
    void *p;
};
static struct buf buffer(VkDeviceSize n, VkBufferUsageFlags u)
{
    struct buf b;
    VkMemoryRequirements r;
    V(vkCreateBuffer(dev, &(VkBufferCreateInfo){.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = n, .usage = u},
                     0, &b.b));
    vkGetBufferMemoryRequirements(dev, b.b, &r);
    V(vkAllocateMemory(
        dev,
        &(VkMemoryAllocateInfo){.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                                .allocationSize = r.size,
                                .memoryTypeIndex = mem(r.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
                                                                             VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)},
        0, &b.m));
    V(vkBindBufferMemory(dev, b.b, b.m, 0));
    V(vkMapMemory(dev, b.m, 0, VK_WHOLE_SIZE, 0, &b.p));
    return b;
}
struct img {
    VkImage i;
    VkImageView v;
    VkDeviceMemory m;
};
static struct img image(VkImageType t, VkFormat f, uint32_t w, uint32_t h, VkImageUsageFlags u)
{
    struct img g;
    VkMemoryRequirements r;
    V(vkCreateImage(dev,
                    &(VkImageCreateInfo){.sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
                                         .imageType = t,
                                         .format = f,
                                         .extent = {w, h, 1},
                                         .mipLevels = 1,
                                         .arrayLayers = 1,
                                         .samples = 1,
                                         .usage = u},
                    0, &g.i));
    vkGetImageMemoryRequirements(dev, g.i, &r);
    V(vkAllocateMemory(dev,
                       &(VkMemoryAllocateInfo){.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
                                               .allocationSize = r.size,
                                               .memoryTypeIndex = mem(r.memoryTypeBits, 0)},
                       0, &g.m));
    V(vkBindImageMemory(dev, g.i, g.m, 0));
    V(vkCreateImageView(
        dev,
        &(VkImageViewCreateInfo){.sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
                                 .image = g.i,
                                 .viewType = t == VK_IMAGE_TYPE_1D ? VK_IMAGE_VIEW_TYPE_1D : VK_IMAGE_VIEW_TYPE_2D,
                                 .format = f,
                                 .subresourceRange = {1, 0, 1, 0, 1}},
        0, &g.v));
    return g;
}
static VkCommandBuffer begin(void)
{
    VkCommandBuffer c;
    V(vkAllocateCommandBuffers(dev,
                               &(VkCommandBufferAllocateInfo){.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
                                                              .commandPool = cp,
                                                              .commandBufferCount = 1},
                               &c));
    V(vkBeginCommandBuffer(c, &(VkCommandBufferBeginInfo){.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}));
    return c;
}
static void end(VkCommandBuffer c)
{
    VkFence f;
    V(vkEndCommandBuffer(c));
    V(vkCreateFence(dev, &(VkFenceCreateInfo){.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}, 0, &f));
    V(vkQueueSubmit(
        q, 1, &(VkSubmitInfo){.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &c},
        f));
    V(vkWaitForFences(dev, 1, &f, 1, 10000000000ull));
    vkDestroyFence(dev, f, 0);
    vkFreeCommandBuffers(dev, cp, 1, &c);
}
static void layout(VkCommandBuffer c, VkImage i, VkImageLayout a, VkImageLayout b)
{
    vkCmdPipelineBarrier(
        c, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, 0, 0, 0, 1,
        &(VkImageMemoryBarrier){.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
                                .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT,
                                .dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT,
                                .oldLayout = a,
                                .newLayout = b,
                                .srcQueueFamilyIndex = ~0u,
                                .dstQueueFamilyIndex = ~0u,
                                .image = i,
                                .subresourceRange = {1, 0, 1, 0, 1}});
}
static void host(VkCommandBuffer c)
{
    vkCmdPipelineBarrier(
        c, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1,
        &(VkMemoryBarrier){VK_STRUCTURE_TYPE_MEMORY_BARRIER, 0, VK_ACCESS_MEMORY_WRITE_BIT, VK_ACCESS_HOST_READ_BIT},
        0, 0, 0, 0);
}
static VkShaderModule mod(const uint32_t *s, size_t n)
{
    VkShaderModule m;
    V(vkCreateShaderModule(
        dev,
        &(VkShaderModuleCreateInfo){.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = n, .pCode = s},
        0, &m));
    return m;
}
static VkDescriptorSetLayout dsl(int n, const VkDescriptorSetLayoutBinding *b, const VkDescriptorBindingFlags *f)
{
    VkDescriptorSetLayout l;
    VkDescriptorSetLayoutBindingFlagsCreateInfo fi = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_BINDING_FLAGS_CREATE_INFO,
        .bindingCount = n,
        .pBindingFlags = f};
    V(vkCreateDescriptorSetLayout(dev,
                                  &(VkDescriptorSetLayoutCreateInfo){
                                      .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
                                      .pNext = f ? &fi : 0,
                                      .flags = f ? VK_DESCRIPTOR_SET_LAYOUT_CREATE_UPDATE_AFTER_BIND_POOL_BIT : 0,
                                      .bindingCount = n,
                                      .pBindings = b},
                                  0, &l));
    return l;
}
static VkDescriptorPool pool(uint32_t sets, uint32_t n, int uab)
{
    VkDescriptorPool p;
    VkDescriptorPoolSize s[] = {{VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, n},
                                {VK_DESCRIPTOR_TYPE_SAMPLER, sets * 2},
                                {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, sets * 2},
                                {VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, sets}};
    V(vkCreateDescriptorPool(
        dev,
        &(VkDescriptorPoolCreateInfo){.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
                                      .flags = uab ? VK_DESCRIPTOR_POOL_CREATE_UPDATE_AFTER_BIND_BIT : 0,
                                      .maxSets = sets,
                                      .poolSizeCount = uab ? 1 : 4,
                                      .pPoolSizes = s},
        0, &p));
    return p;
}
static VkDescriptorSet set(VkDescriptorPool p, VkDescriptorSetLayout l, uint32_t var)
{
    VkDescriptorSet s;
    VkDescriptorSetVariableDescriptorCountAllocateInfo v = {
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_VARIABLE_DESCRIPTOR_COUNT_ALLOCATE_INFO,
        .descriptorSetCount = 1,
        .pDescriptorCounts = &var};
    V(vkAllocateDescriptorSets(dev,
                               &(VkDescriptorSetAllocateInfo){.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
                                                              .pNext = var ? &v : 0,
                                                              .descriptorPool = p,
                                                              .descriptorSetCount = 1,
                                                              .pSetLayouts = &l},
                               &s));
    return s;
}
static void wbuf(VkDescriptorSet s, uint32_t b, VkDescriptorType t, VkBuffer x)
{
    VkDescriptorBufferInfo i = {x, 0, VK_WHOLE_SIZE};
    vkUpdateDescriptorSets(dev, 1,
                           &(VkWriteDescriptorSet){.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
                                                   .dstSet = s,
                                                   .dstBinding = b,
                                                   .descriptorCount = 1,
                                                   .descriptorType = t,
                                                   .pBufferInfo = &i},
                           0, 0);
}
static void wimg(VkDescriptorSet s, uint32_t b, uint32_t e, VkDescriptorType t, VkSampler m, VkImageView v)
{
    VkDescriptorImageInfo i = {m, v, VK_IMAGE_LAYOUT_GENERAL};
    vkUpdateDescriptorSets(dev, 1,
                           &(VkWriteDescriptorSet){.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
                                                   .dstSet = s,
                                                   .dstBinding = b,
                                                   .dstArrayElement = e,
                                                   .descriptorCount = 1,
                                                   .descriptorType = t,
                                                   .pImageInfo = &i},
                           0, 0);
}
static VkPipelineLayout pl(int n, VkDescriptorSetLayout *l)
{
    VkPipelineLayout p;
    V(vkCreatePipelineLayout(dev,
                             &(VkPipelineLayoutCreateInfo){
                                 .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
                                 .setLayoutCount = n,
                                 .pSetLayouts = l,
                                 .pushConstantRangeCount = 1,
                                 .pPushConstantRanges = &(VkPushConstantRange){VK_SHADER_STAGE_VERTEX_BIT, 0, 8}},
                             0, &p));
    return p;
}
static VkPipeline comp(VkPipelineLayout l, const uint32_t *s, size_t n)
{
    VkPipeline p;
    double t = now();
    V(vkCreateComputePipelines(
        dev, 0, 1,
        &(VkComputePipelineCreateInfo){.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
                                       .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                                                 .stage = VK_SHADER_STAGE_COMPUTE_BIT,
                                                 .module = mod(s, n),
                                                 .pName = "main"},
                                       .layout = l},
        0, &p));
    printf("     pipeline %.1f ms\n", now() - t);
    return p;
}
enum { W = 256 };
static VkRenderPass rp;
static VkFramebuffer fb;
static struct img rt;
static struct buf rb;
static VkPipeline gfx(VkPipelineLayout l, const uint32_t *vs, size_t vn, const uint32_t *fs, size_t fn, int vb)
{
    VkPipeline p;
    double t = now();
    VkPipelineShaderStageCreateInfo st[] = {{.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                                             .stage = VK_SHADER_STAGE_VERTEX_BIT,
                                             .module = mod(vs, vn),
                                             .pName = "main"},
                                            {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
                                             .stage = VK_SHADER_STAGE_FRAGMENT_BIT,
                                             .module = mod(fs, fn),
                                             .pName = "main"}};
    VkVertexInputAttributeDescription at[] = {{0, 0, VK_FORMAT_R32G32_SFLOAT, 0},
                                              {1, 0, VK_FORMAT_R32G32B32A32_SFLOAT, 8}};
    VkVertexInputBindingDescription bd = {0, 24, 0};
    VkViewport vp = {0, 0, W, W, 0, 1};
    VkRect2D sc = {{0, 0}, {W, W}};
    V(vkCreateGraphicsPipelines(
        dev, 0, 1,
        &(VkGraphicsPipelineCreateInfo){
            .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
            .stageCount = 2,
            .pStages = st,
            .pVertexInputState =
                &(VkPipelineVertexInputStateCreateInfo){.sType =
                                                            VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO,
                                                        .vertexBindingDescriptionCount = vb,
                                                        .pVertexBindingDescriptions = &bd,
                                                        .vertexAttributeDescriptionCount = vb * 2,
                                                        .pVertexAttributeDescriptions = at},
            .pInputAssemblyState =
                &(VkPipelineInputAssemblyStateCreateInfo){
                    .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
                    .topology = vb ? VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST : VK_PRIMITIVE_TOPOLOGY_TRIANGLE_STRIP},
            .pViewportState =
                &(VkPipelineViewportStateCreateInfo){.sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
                                                     .viewportCount = 1,
                                                     .pViewports = &vp,
                                                     .scissorCount = 1,
                                                     .pScissors = &sc},
            .pRasterizationState =
                &(VkPipelineRasterizationStateCreateInfo){
                    .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .lineWidth = 1},
            .pMultisampleState =
                &(VkPipelineMultisampleStateCreateInfo){
                    .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, .rasterizationSamples = 1},
            .pColorBlendState =
                &(VkPipelineColorBlendStateCreateInfo){
                    .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
                    .attachmentCount = 1,
                    .pAttachments = &(VkPipelineColorBlendAttachmentState){.colorWriteMask = 15}},
            .layout = l,
            .renderPass = rp},
        0, &p));
    printf("     pipeline %.1f ms\n", now() - t);
    return p;
}
static void pass(VkCommandBuffer c)
{
    VkClearValue cv = {.color.float32 = {0.2f, 0.4f, 0.6f, 1}};
    vkCmdBeginRenderPass(c,
                         &(VkRenderPassBeginInfo){.sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO,
                                                  .renderPass = rp,
                                                  .framebuffer = fb,
                                                  .renderArea = {{0, 0}, {W, W}},
                                                  .clearValueCount = 1,
                                                  .pClearValues = &cv},
                         0);
}
static void read_back(VkCommandBuffer c)
{
    vkCmdCopyImageToBuffer(c, rt.i, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, rb.b, 1,
                           &(VkBufferImageCopy){.imageSubresource = {1, 0, 0, 1}, .imageExtent = {W, W, 1}});
    host(c);
}
static int near(uint32_t px, int r, int g, int b)
{
    int d[3] = {(int)(px & 255) - r, (int)(px >> 8 & 255) - g, (int)(px >> 16 & 255) - b};
    for (int i = 0; i < 3; i++)
        if (d[i] < -2 || d[i] > 2)
            return 0;
    return 1;
}
static int done(void)
{
    V(vkDeviceWaitIdle(dev));
    printf("%s\n", bad ? "some checks failed" : "all checks passed");
    return !!bad;
}
/* The argument is the last check to run, 1 to 6. */
int main(int argc, char **argv)
{
    int last = argc > 1 ? atoi(argv[1]) : 6;
    setvbuf(stdout, 0, _IOLBF, 0);
    V(vkCreateInstance(
        &(VkInstanceCreateInfo){.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
                                .pApplicationInfo = &(VkApplicationInfo){.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                                                                         .apiVersion = VK_API_VERSION_1_2}},
        0, &inst));
    uint32_t n = 1;
    VkResult r = vkEnumeratePhysicalDevices(inst, &n, &pd);
    if (r < 0 || !n) {
        printf("FAIL no device (%d)\n", r);
        return 2;
    }
    props = (VkPhysicalDeviceProperties2){.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext = &sg};
    vkGetPhysicalDeviceProperties2(pd, &props);
    vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    printf("     %s, Vulkan %u.%u.%u, %s, warps of %u\n", props.properties.deviceName,
           VK_API_VERSION_MAJOR(props.properties.apiVersion), VK_API_VERSION_MINOR(props.properties.apiVersion),
           VK_API_VERSION_PATCH(props.properties.apiVersion), p12.driverInfo, sg.subgroupSize);
    VkPhysicalDeviceVulkan12Features f12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
    VkPhysicalDeviceFeatures2 f2 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2, .pNext = &f12};
    vkGetPhysicalDeviceFeatures2(pd, &f2);
    int index = f12.descriptorBindingPartiallyBound && f12.descriptorBindingVariableDescriptorCount &&
                f12.runtimeDescriptorArray && f12.descriptorBindingSampledImageUpdateAfterBind &&
                f12.shaderSampledImageArrayNonUniformIndexing &&
                p12.maxPerStageDescriptorUpdateAfterBindSampledImages >= 16384;
    say(index, "offers texture lists of 2 x 8192");
    say(f12.scalarBlockLayout && f12.bufferDeviceAddress, "offers scalar layout and buffer addresses");
    VkPhysicalDeviceVulkan12Features e = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES,
                                          .descriptorBindingPartiallyBound = index,
                                          .descriptorBindingVariableDescriptorCount = index,
                                          .runtimeDescriptorArray = index,
                                          .descriptorBindingSampledImageUpdateAfterBind = index,
                                          .shaderSampledImageArrayNonUniformIndexing = index};
    float pr = 1;
    double t = now();
    V(vkCreateDevice(
        pd,
        &(VkDeviceCreateInfo){.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
                              .pNext = &e,
                              .queueCreateInfoCount = 1,
                              .pQueueCreateInfos =
                                  &(VkDeviceQueueCreateInfo){.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
                                                             .queueCount = 1,
                                                             .pQueuePriorities = &pr}},
        0, &dev));
    printf("     device %.1f ms\n", now() - t);
    vkGetDeviceQueue(dev, 0, 0, &q);
    V(vkCreateCommandPool(dev, &(VkCommandPoolCreateInfo){.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}, 0,
                          &cp));
    rt = image(VK_IMAGE_TYPE_2D, VK_FORMAT_R8G8B8A8_UNORM, W, W,
               VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
    rb = buffer(W * W * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    uint32_t *px = rb.p;
    V(vkCreateRenderPass(
        dev,
        &(VkRenderPassCreateInfo){
            .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
            .attachmentCount = 1,
            .pAttachments = &(VkAttachmentDescription){.format = VK_FORMAT_R8G8B8A8_UNORM,
                                                       .samples = 1,
                                                       .loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR,
                                                       .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
                                                       .finalLayout = VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL},
            .subpassCount = 1,
            .pSubpasses =
                &(VkSubpassDescription){.colorAttachmentCount = 1,
                                        .pColorAttachments =
                                            &(VkAttachmentReference){0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL}},
            .dependencyCount = 1,
            .pDependencies =
                &(VkSubpassDependency){0, VK_SUBPASS_EXTERNAL, VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
                                       VK_PIPELINE_STAGE_TRANSFER_BIT, VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,
                                       VK_ACCESS_TRANSFER_READ_BIT, 0}},
        0, &rp));
    V(vkCreateFramebuffer(dev,
                          &(VkFramebufferCreateInfo){.sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO,
                                                     .renderPass = rp,
                                                     .attachmentCount = 1,
                                                     .pAttachments = &rt.v,
                                                     .width = W,
                                                     .height = W,
                                                     .layers = 1},
                          0, &fb));
    /* 1: a cleared picture */
    VkCommandBuffer c = begin();
    pass(c);
    vkCmdEndRenderPass(c);
    read_back(c);
    end(c);
    int ok = 1;
    for (int i = 0; i < W * W; i++)
        ok &= near(px[i], 51, 102, 153);
    say(ok, "a cleared picture");
    if (last < 2)
        return done();
    /* 2: a triangle, a vertex buffer, a uniform buffer */
    VkDescriptorPool dp = pool(4, 8, 0);
    VkDescriptorSetLayout ul =
        dsl(1, &(VkDescriptorSetLayoutBinding){0, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, 1, VK_SHADER_STAGE_ALL, 0}, 0);
    VkPipelineLayout tl = pl(1, &ul);
    VkPipeline tp = gfx(tl, tri_vert, sizeof tri_vert, tri_frag, sizeof tri_frag, 1);
    struct buf vb = buffer(4096, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT),
               ub = buffer(256, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT);
    float vt[] = {-1, -1, 1, 0, 0, 1, 3, -1, 1, 0, 0, 1, -1, 3, 1, 0, 0, 1};
    memcpy(vb.p, vt, sizeof vt);
    float u[] = {0.5f, 0.5f, 0.5f, 1};
    memcpy(ub.p, u, sizeof u);
    VkDescriptorSet us = set(dp, ul, 0);
    wbuf(us, 0, VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER, ub.b);
    VkDeviceSize zero = 0;
    c = begin();
    pass(c);
    vkCmdBindPipeline(c, 0, tp);
    vkCmdBindDescriptorSets(c, 0, tl, 0, 1, &us, 0, 0);
    vkCmdBindVertexBuffers(c, 0, 1, &vb.b, &zero);
    vkCmdDraw(c, 3, 1, 0, 0);
    vkCmdEndRenderPass(c);
    read_back(c);
    end(c);
    ok = near(px[80 * W + 80], 128, 0, 0) && near(px[10 * W + 10], 51, 102, 153) &&
         near(px[250 * W + 250], 51, 102, 153);
    say(ok, "a triangle, half its size and half as bright");
    if (last < 3)
        return done();
    /* 3: arithmetic, against the CPU */
    VkDescriptorSetLayoutBinding sb[] = {{0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_ALL, 0},
                                         {1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_ALL, 0}};
    VkDescriptorSetLayout sl = dsl(2, sb, 0);
    VkPipelineLayout cl = pl(1, &sl);
    struct buf in = buffer(8 * 65536, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT),
               out = buffer(16 * 65536, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
    uint32_t *a = in.p, *o = out.p;
    uint64_t s = 88172645463325252ull;
    for (int i = 0; i < 2 * 65536; i++) {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        a[i] = (uint32_t)s >> (s >> 40 & 31);
        if (i & 1 && !a[i])
            a[i] = 1;
    }
    a[0] = ~0u;
    a[1] = 1;
    a[2] = ~0u;
    a[3] = ~0u;
    a[4] = 0x80000000u;
    a[5] = 3;
    VkDescriptorSet ss = set(dp, sl, 0);
    wbuf(ss, 0, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, out.b);
    wbuf(ss, 1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, in.b);
    VkPipeline mpipe = comp(cl, math_comp, sizeof math_comp), sp = comp(cl, sub_comp, sizeof sub_comp);
    c = begin();
    vkCmdBindPipeline(c, 1, mpipe);
    vkCmdBindDescriptorSets(c, 1, cl, 0, 1, &ss, 0, 0);
    vkCmdDispatch(c, 1024, 1, 1);
    host(c);
    end(c);
    ok = 1;
    for (int i = 0; i < 65536; i++) {
        uint32_t x = a[2 * i], y = a[2 * i + 1];
        int32_t d = y & 0xffff;
        if (d < 1)
            d = 1;
        ok &= o[4 * i] == x / y && o[4 * i + 1] == x % y && (int32_t)o[4 * i + 2] == (int32_t)x / d &&
              o[4 * i + 3] == (x >> (y & 31)) * y;
    }
    say(ok, "65536 divisions, remainders and shifts");
    if (last < 4)
        return done();
    /* 4: warps */
    memset(o, 255, 4 * 192);
    c = begin();
    vkCmdBindPipeline(c, 1, sp);
    vkCmdBindDescriptorSets(c, 1, cl, 0, 1, &ss, 0, 0);
    vkCmdDispatch(c, 1, 1, 1);
    host(c);
    end(c);
    uint32_t wrong = 0;
    ok = 1;
    for (int i = 0; i < 64; i++) {
        wrong |= o[i];
        ok &= o[64 + i] == sg.subgroupSize;
    }
    printf("     warp size %u, wrong operations %x\n", o[64], wrong);
    say(ok && !wrong, "operations across a warp");
    if (last < 5)
        return done();
    /* 5: two lists of 8192 textures, updated after they were bound */
    if (index) {
        enum { T = 64, L = 8192, G = 16 };
        VkDescriptorBindingFlags bf = VK_DESCRIPTOR_BINDING_UPDATE_AFTER_BIND_BIT |
                                      VK_DESCRIPTOR_BINDING_PARTIALLY_BOUND_BIT |
                                      VK_DESCRIPTOR_BINDING_VARIABLE_DESCRIPTOR_COUNT_BIT;
        VkDescriptorSetLayoutBinding b0[] = {{0, VK_DESCRIPTOR_TYPE_SAMPLER, 2, VK_SHADER_STAGE_ALL, 0},
                                             {1, VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 1, VK_SHADER_STAGE_ALL, 0},
                                             {2, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_ALL, 0}};
        VkDescriptorSetLayoutBinding b1 = {0, VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, L, VK_SHADER_STAGE_ALL, 0};
        VkDescriptorSetLayout ls[] = {dsl(3, b0, 0), dsl(1, &b1, &bf), dsl(1, &b1, &bf)};
        VkPipelineLayout hl = pl(3, ls);
        VkPipeline hp = gfx(hl, heap_vert, sizeof heap_vert, heap_frag, sizeof heap_frag, 0);
        VkDescriptorSet hs[] = {set(dp, ls[0], 0), set(pool(1, L, 1), ls[1], L), set(pool(1, L, 1), ls[2], L)};
        VkSampler sm;
        V(vkCreateSampler(dev, &(VkSamplerCreateInfo){.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, .maxLod = 16},
                          0, &sm));
        static struct img tx[T], tm[T], pli;
        struct buf up = buffer(T * 256 * 2 + 256, VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
        uint8_t *ud = up.p;
        c = begin();
        pli = image(VK_IMAGE_TYPE_2D, VK_FORMAT_R8G8B8A8_UNORM, 1, 1,
                    VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT);
        VkClearColorValue pv = {.float32 = {0, 0, 100 / 255.f, 1}};
        VkImageSubresourceRange sr = {1, 0, 1, 0, 1};
        layout(c, pli.i, 0, 1);
        vkCmdClearColorImage(c, pli.i, 1, &pv, 1, &sr);
        for (int i = 0; i < T; i++) {
            tx[i] = image(VK_IMAGE_TYPE_2D, VK_FORMAT_R8G8B8A8_UNORM, 1 + i, 1,
                          VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT);
            tm[i] = image(VK_IMAGE_TYPE_1D, VK_FORMAT_R8_UINT, 2, 1,
                          VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT);
            layout(c, tx[i].i, 0, 1);
            layout(c, tm[i].i, 0, 1);
            VkClearColorValue v = {.float32 = {i * 3 / 255.f, 0, 0, 1}};
            vkCmdClearColorImage(c, tx[i].i, 1, &v, 1, &sr);
            ud[i * 4] = 0;
            ud[i * 4 + 1] = (uint8_t)(255 - i * 2);
            vkCmdCopyBufferToImage(c, up.b, tm[i].i, 1, 1,
                                   &(VkBufferImageCopy){.bufferOffset = i * 4,
                                                        .imageSubresource = {1, 0, 0, 1},
                                                        .imageExtent = {2, 1, 1}});
        }
        layout(c, pli.i, 1, 1);
        layout(c, tx[0].i, 1, 1);
        end(c);
        struct buf ix = buffer(4 * G * G, VK_BUFFER_USAGE_STORAGE_BUFFER_BIT);
        uint32_t *xi = ix.p;
        uint32_t where[T];
        for (int i = 0; i < T; i++)
            where[i] = i < 4 ? (uint32_t[]){0, 1, 4095, 8191}[i] : (uint32_t)(i * 127 + 13);
        for (int i = 0; i < G * G; i++)
            xi[i] = where[(i * 7) % T];
        wimg(hs[0], 0, 0, VK_DESCRIPTOR_TYPE_SAMPLER, sm, 0);
        wimg(hs[0], 0, 1, VK_DESCRIPTOR_TYPE_SAMPLER, sm, 0);
        wimg(hs[0], 1, 0, VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 0, pli.v);
        wbuf(hs[0], 2, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, ix.b);
        uint32_t pc[] = {0, G};
        c = begin();
        pass(c);
        vkCmdBindPipeline(c, 0, hp);
        vkCmdBindDescriptorSets(c, 0, hl, 0, 3, hs, 0, 0);
        vkCmdPushConstants(c, hl, VK_SHADER_STAGE_VERTEX_BIT, 0, 8, pc);
        vkCmdDraw(c, 4, G * G, 0, 0);
        vkCmdEndRenderPass(c);
        read_back(c);
        for (int i = 0; i < T; i++) {
            wimg(hs[1], 0, where[i], VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 0, tx[i].v);
            wimg(hs[2], 0, 8191 - where[i], VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE, 0, tm[i].v);
        }
        end(c);
        int miss = 0;
        for (int i = 0; i < G * G; i++) {
            int k = (i * 7) % T;
            uint32_t p = px[(i / G * (W / G) + 8) * W + i % G * (W / G) + 8];
            if (!near(p, k * 3, 255 - k * 2, 100 + k + 1)) {
                if (miss++ < 4)
                    printf("     cell %d: %08x, not %02x %02x %02x\n", i, p, k * 3, 255 - k * 2, 101 + k);
            }
        }
        say(!miss, "two lists of 8192 textures, filled after binding");
        if (last < 6)
            return done();
        /* 6: what a draw costs the CPU */
        enum { D = 4000 };
        for (int rep = 0; rep < 3; rep++) {
            t = now();
            c = begin();
            pass(c);
            vkCmdBindPipeline(c, 0, hp);
            for (int i = 0; i < D; i++) {
                vkCmdBindDescriptorSets(c, 0, hl, 0, 3, hs, 0, 0);
                pc[0] = i & 127;
                vkCmdPushConstants(c, hl, VK_SHADER_STAGE_VERTEX_BIT, 0, 8, pc);
                vkCmdDraw(c, 4, 1, 0, i % (G * G));
            }
            vkCmdEndRenderPass(c);
            double t2 = now();
            end(c);
            printf("     %d draws with texture lists: %.2f us each to record, %.1f ms to run\n", D,
                   (t2 - t) * 1e3 / D, now() - t2);
        }
        for (int rep = 0; rep < 3; rep++) {
            t = now();
            c = begin();
            pass(c);
            vkCmdBindPipeline(c, 0, tp);
            vkCmdBindVertexBuffers(c, 0, 1, &vb.b, &zero);
            for (int i = 0; i < D; i++) {
                vkCmdBindDescriptorSets(c, 0, tl, 0, 1, &us, 0, 0);
                vkCmdDraw(c, 3, 1, 0, 0);
            }
            vkCmdEndRenderPass(c);
            double t2 = now();
            end(c);
            printf("     %d plain draws: %.2f us each to record, %.1f ms to run\n", D, (t2 - t) * 1e3 / D,
                   now() - t2);
        }
    }
    return done();
}
