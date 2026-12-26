/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The Vulkan add-on's own page: does it work on this handheld? The page and the
 * turning cube are drawn with Vulkan in a window, the way a port does it. A runs
 * the checks (check.c), B leaves. A birdOS app under bird-kiosk (docs/APPS.md). */
#include <SDL.h>
#include <SDL_vulkan.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include <vulkan/vulkan.h>
#include "bird-kit.h"
#include "cube.frag.h"
#include "cube.vert.h"
#include "page.frag.h"
#include "page.vert.h"

enum { CUBE_X = 440, CUBE_Y = 90, CUBE_SIZE = 260, IMAGES = 8, MOVE_MS = 10000 };

#define TRY(call) do { VkResult r_ = (call); if (r_ < 0) fail(#call, r_); } while (0)

static VkInstance instance;
static VkPhysicalDevice chip;
static VkDevice device;
static VkQueue queue;
static VkSurfaceKHR surface;
static VkSwapchainKHR chain;
static VkExtent2D size;
static VkRenderPass pass;
static VkFramebuffer frames[IMAGES];
static VkSemaphore shown[IMAGES], ready;
static VkFence idle;
static VkCommandPool commands;
static VkCommandBuffer command;
static VkBuffer upload;
static uint32_t *pixels;
static VkImage page;
static VkDescriptorSet set;
static VkPipelineLayout page_layout, cube_layout;
static VkPipeline page_pipeline, cube_pipeline;
static bool page_new;       /* the texture has no contents yet */
static SDL_Window *window;
static char chip_name[VK_MAX_PHYSICAL_DEVICE_NAME_SIZE], driver[80];

/* Goes to Bird/log/app-vulkan.log, and birdOS says that the app stopped. */
static _Noreturn void fail(const char *what, int code)
{
    printf("%s: %d %s\n", what, code, SDL_GetError());
    fflush(stdout);
    _exit(1);
}

static uint32_t memory_type(uint32_t allowed, VkMemoryPropertyFlags wanted)
{
    VkPhysicalDeviceMemoryProperties all;
    vkGetPhysicalDeviceMemoryProperties(chip, &all);
    for (uint32_t i = 0; i < all.memoryTypeCount; i++)
        if (allowed >> i & 1 && (all.memoryTypes[i].propertyFlags & wanted) == wanted)
            return i;
    fail("memory type", 0);
}

static VkDeviceMemory allocate(VkMemoryRequirements need, VkMemoryPropertyFlags wanted)
{
    VkDeviceMemory memory;
    TRY(vkAllocateMemory(device, &(VkMemoryAllocateInfo){
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size,
        .memoryTypeIndex = memory_type(need.memoryTypeBits, wanted) }, NULL, &memory));
    return memory;
}

static void open_device(void)
{
    const char *names[8], *swapchain = VK_KHR_SWAPCHAIN_EXTENSION_NAME;
    unsigned count = 8;
    if (!SDL_Vulkan_GetInstanceExtensions(window, &count, names))
        fail("window extensions", 0);
    TRY(vkCreateInstance(&(VkInstanceCreateInfo){
        .sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,
        .pApplicationInfo = &(VkApplicationInfo){ .sType = VK_STRUCTURE_TYPE_APPLICATION_INFO,
                                                  .apiVersion = VK_API_VERSION_1_2 },
        .enabledExtensionCount = count, .ppEnabledExtensionNames = names }, NULL, &instance));
    uint32_t one = 1;
    TRY(vkEnumeratePhysicalDevices(instance, &one, &chip));
    if (!one)
        fail("no Vulkan device", 0);
    VkPhysicalDeviceDriverProperties about = { .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES };
    VkPhysicalDeviceProperties2 all = { .sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext = &about };
    vkGetPhysicalDeviceProperties2(chip, &all);
    snprintf(chip_name, sizeof(chip_name), "%s", all.properties.deviceName);
    snprintf(driver, sizeof(driver), "VULKAN %u.%u", VK_API_VERSION_MAJOR(all.properties.apiVersion),
             VK_API_VERSION_MINOR(all.properties.apiVersion));
    printf("%s, %s, %s\n", chip_name, driver, about.driverInfo);
    if (!SDL_Vulkan_CreateSurface(window, instance, &surface))
        fail("window surface", 0);
    VkBool32 can = VK_FALSE;
    TRY(vkGetPhysicalDeviceSurfaceSupportKHR(chip, 0, surface, &can));
    if (!can)
        fail("can not show pictures", 0);
    float priority = 1;
    TRY(vkCreateDevice(chip, &(VkDeviceCreateInfo){
        .sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1,
        .pQueueCreateInfos = &(VkDeviceQueueCreateInfo){ .sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
                                                         .queueCount = 1, .pQueuePriorities = &priority },
        .enabledExtensionCount = 1, .ppEnabledExtensionNames = &swapchain }, NULL, &device));
    vkGetDeviceQueue(device, 0, 0, &queue);
}

static VkFormat pick_format(VkColorSpaceKHR *space)
{
    VkSurfaceFormatKHR all[32];
    uint32_t count = 32;
    TRY(vkGetPhysicalDeviceSurfaceFormatsKHR(chip, surface, &count, all));
    for (uint32_t i = 0; i < count; i++)
        if (all[i].format == VK_FORMAT_B8G8R8A8_UNORM || all[i].format == VK_FORMAT_R8G8B8A8_UNORM)
            return *space = all[i].colorSpace, all[i].format;
    return *space = all[0].colorSpace, all[0].format;
}

static void open_chain(void)
{
    VkSurfaceCapabilitiesKHR can;
    VkColorSpaceKHR space;
    VkFormat format = pick_format(&space);
    TRY(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(chip, surface, &can));
    size = can.currentExtent;
    if (size.width == UINT32_MAX) {
        int w, h;
        SDL_Vulkan_GetDrawableSize(window, &w, &h);
        size = (VkExtent2D){ w, h };
    }
    uint32_t count = can.minImageCount < 3 ? 3 : can.minImageCount;
    if (can.maxImageCount && count > can.maxImageCount)
        count = can.maxImageCount;
    TRY(vkCreateSwapchainKHR(device, &(VkSwapchainCreateInfoKHR){
        .sType = VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR, .surface = surface, .minImageCount = count,
        .imageFormat = format, .imageColorSpace = space, .imageExtent = size, .imageArrayLayers = 1,
        .imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT, .preTransform = can.currentTransform,
        .compositeAlpha = can.supportedCompositeAlpha & VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR ?
            VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR : VK_COMPOSITE_ALPHA_PRE_MULTIPLIED_BIT_KHR,
        .presentMode = VK_PRESENT_MODE_FIFO_KHR, .clipped = VK_TRUE }, NULL, &chain));
    TRY(vkCreateRenderPass(device, &(VkRenderPassCreateInfo){
        .sType = VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO, .attachmentCount = 1,
        .pAttachments = &(VkAttachmentDescription){
            .format = format, .samples = VK_SAMPLE_COUNT_1_BIT, .loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
            .storeOp = VK_ATTACHMENT_STORE_OP_STORE, .finalLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR },
        .subpassCount = 1, .pSubpasses = &(VkSubpassDescription){
            .colorAttachmentCount = 1, .pColorAttachments = &(VkAttachmentReference){
                0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL } },
        .dependencyCount = 1, .pDependencies = &(VkSubpassDependency){
            .srcSubpass = VK_SUBPASS_EXTERNAL, .srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
            .dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
            .dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT } }, NULL, &pass));
    VkImage images[IMAGES];
    count = IMAGES;
    if (vkGetSwapchainImagesKHR(device, chain, &count, images) != VK_SUCCESS)
        fail("too many pictures", count);
    for (uint32_t i = 0; i < count; i++) {
        VkImageView view;
        TRY(vkCreateImageView(device, &(VkImageViewCreateInfo){
            .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = images[i],
            .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format,
            .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } }, NULL, &view));
        TRY(vkCreateFramebuffer(device, &(VkFramebufferCreateInfo){
            .sType = VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO, .renderPass = pass, .attachmentCount = 1,
            .pAttachments = &view, .width = size.width, .height = size.height, .layers = 1 }, NULL, &frames[i]));
        TRY(vkCreateSemaphore(device, &(VkSemaphoreCreateInfo){
            .sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO }, NULL, &shown[i]));
    }
    printf("window %u x %u, %u pictures\n", size.width, size.height, count);
}

/* The kit draws the page in memory; it reaches the chip as one texture. */
static void open_page(VkDescriptorSetLayout *layout)
{
    VkMemoryRequirements need;
    VkDeviceMemory memory;
    TRY(vkCreateBuffer(device, &(VkBufferCreateInfo){
        .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = KIT_W * KIT_H * 4,
        .usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT }, NULL, &upload));
    vkGetBufferMemoryRequirements(device, upload, &need);
    memory = allocate(need, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    TRY(vkBindBufferMemory(device, upload, memory, 0));
    TRY(vkMapMemory(device, memory, 0, VK_WHOLE_SIZE, 0, (void **)&pixels));

    TRY(vkCreateImage(device, &(VkImageCreateInfo){
        .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D,
        .format = VK_FORMAT_B8G8R8A8_UNORM, .extent = { KIT_W, KIT_H, 1 }, .mipLevels = 1, .arrayLayers = 1,
        .samples = VK_SAMPLE_COUNT_1_BIT,
        .usage = VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT }, NULL, &page));
    vkGetImageMemoryRequirements(device, page, &need);
    TRY(vkBindImageMemory(device, page, allocate(need, 0), 0));
    page_new = true;

    VkImageView view;
    VkSampler sampler;
    VkDescriptorPool pool;
    TRY(vkCreateImageView(device, &(VkImageViewCreateInfo){
        .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, .image = page, .viewType = VK_IMAGE_VIEW_TYPE_2D,
        .format = VK_FORMAT_B8G8R8A8_UNORM,
        .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } }, NULL, &view));
    TRY(vkCreateSampler(device, &(VkSamplerCreateInfo){ .sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO,
        .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
        .addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE }, NULL, &sampler));
    TRY(vkCreateDescriptorSetLayout(device, &(VkDescriptorSetLayoutCreateInfo){
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, .bindingCount = 1,
        .pBindings = &(VkDescriptorSetLayoutBinding){ 0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1,
                                                      VK_SHADER_STAGE_FRAGMENT_BIT, NULL } }, NULL, layout));
    TRY(vkCreateDescriptorPool(device, &(VkDescriptorPoolCreateInfo){
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, .maxSets = 1, .poolSizeCount = 1,
        .pPoolSizes = &(VkDescriptorPoolSize){ VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1 } }, NULL, &pool));
    TRY(vkAllocateDescriptorSets(device, &(VkDescriptorSetAllocateInfo){
        .sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, .descriptorPool = pool,
        .descriptorSetCount = 1, .pSetLayouts = layout }, &set));
    vkUpdateDescriptorSets(device, 1, &(VkWriteDescriptorSet){
        .sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, .dstSet = set, .descriptorCount = 1,
        .descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
        .pImageInfo = &(VkDescriptorImageInfo){ sampler, view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL } }, 0, NULL);
}

static VkShaderModule shader(const uint32_t *code, size_t bytes)
{
    VkShaderModule module;
    TRY(vkCreateShaderModule(device, &(VkShaderModuleCreateInfo){
        .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, .codeSize = bytes, .pCode = code }, NULL, &module));
    return module;
}

/* Neither pipeline has vertex buffers; the cube shows only what faces the player. */
static VkPipeline pipeline(VkPipelineLayout layout, VkShaderModule vertex, VkShaderModule fragment, VkViewport where)
{
    VkPipeline made;
    VkRect2D all = { { 0, 0 }, size };
    TRY(vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &(VkGraphicsPipelineCreateInfo){
        .sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .stageCount = 2,
        .pStages = (VkPipelineShaderStageCreateInfo[]){
            { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
              .stage = VK_SHADER_STAGE_VERTEX_BIT, .module = vertex, .pName = "main" },
            { .sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
              .stage = VK_SHADER_STAGE_FRAGMENT_BIT, .module = fragment, .pName = "main" } },
        .pVertexInputState = &(VkPipelineVertexInputStateCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO },
        .pInputAssemblyState = &(VkPipelineInputAssemblyStateCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
            .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST },
        .pViewportState = &(VkPipelineViewportStateCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, .viewportCount = 1,
            .pViewports = &where, .scissorCount = 1, .pScissors = &all },
        .pRasterizationState = &(VkPipelineRasterizationStateCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .lineWidth = 1,
            .cullMode = VK_CULL_MODE_BACK_BIT, .frontFace = VK_FRONT_FACE_CLOCKWISE },
        .pMultisampleState = &(VkPipelineMultisampleStateCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
            .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT },
        .pColorBlendState = &(VkPipelineColorBlendStateCreateInfo){
            .sType = VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, .attachmentCount = 1,
            .pAttachments = &(VkPipelineColorBlendAttachmentState){ .colorWriteMask = 15 } },
        .layout = layout, .renderPass = pass }, NULL, &made));
    return made;
}

static void open_vulkan(void)
{
    VkDescriptorSetLayout texture;
    open_device();
    open_chain();
    open_page(&texture);
    TRY(vkCreatePipelineLayout(device, &(VkPipelineLayoutCreateInfo){
        .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .setLayoutCount = 1,
        .pSetLayouts = &texture }, NULL, &page_layout));
    TRY(vkCreatePipelineLayout(device, &(VkPipelineLayoutCreateInfo){
        .sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, .pushConstantRangeCount = 1,
        .pPushConstantRanges = &(VkPushConstantRange){ VK_SHADER_STAGE_VERTEX_BIT, 0, 4 } }, NULL, &cube_layout));
    float x = size.width / (float)KIT_W, y = size.height / (float)KIT_H;
    page_pipeline = pipeline(page_layout, shader(page_vert, sizeof(page_vert)), shader(page_frag, sizeof(page_frag)),
                             (VkViewport){ 0, 0, size.width, size.height, 0, 1 });
    cube_pipeline = pipeline(cube_layout, shader(cube_vert, sizeof(cube_vert)), shader(cube_frag, sizeof(cube_frag)),
                             (VkViewport){ CUBE_X * x, CUBE_Y * y, CUBE_SIZE * x, CUBE_SIZE * y, 0, 1 });
    TRY(vkCreateSemaphore(device, &(VkSemaphoreCreateInfo){
        .sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO }, NULL, &ready));
    TRY(vkCreateFence(device, &(VkFenceCreateInfo){ .sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO,
                                                    .flags = VK_FENCE_CREATE_SIGNALED_BIT }, NULL, &idle));
    TRY(vkCreateCommandPool(device, &(VkCommandPoolCreateInfo){
        .sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
        .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT }, NULL, &commands));
    TRY(vkAllocateCommandBuffers(device, &(VkCommandBufferAllocateInfo){
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = commands,
        .commandBufferCount = 1 }, &command));
}

static void page_barrier(VkImageLayout from, VkImageLayout to, VkPipelineStageFlags before,
                         VkPipelineStageFlags after, VkAccessFlags written, VkAccessFlags read)
{
    vkCmdPipelineBarrier(command, before, after, 0, 0, NULL, 0, NULL, 1, &(VkImageMemoryBarrier){
        .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, .srcAccessMask = written, .dstAccessMask = read,
        .oldLayout = from, .newLayout = to, .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .image = page,
        .subresourceRange = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 } });
}

static void picture(float angle)
{
    int x, y, w, h;
    uint32_t image;
    TRY(vkWaitForFences(device, 1, &idle, VK_TRUE, UINT64_MAX));
    TRY(vkAcquireNextImageKHR(device, chain, UINT64_MAX, ready, VK_NULL_HANDLE, &image));
    TRY(vkResetFences(device, 1, &idle));
    TRY(vkBeginCommandBuffer(command, &(VkCommandBufferBeginInfo){
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT }));
    if (kit_damage(&x, &y, &w, &h)) {
        size_t first = (size_t)y * KIT_W + x;
        for (int row = 0; row < h; row++)
            memcpy(pixels + first + row * KIT_W, kit_canvas() + first + row * KIT_W, w * 4);
        page_barrier(page_new ? VK_IMAGE_LAYOUT_UNDEFINED : VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                     VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
                     VK_PIPELINE_STAGE_TRANSFER_BIT, 0, VK_ACCESS_TRANSFER_WRITE_BIT);
        vkCmdCopyBufferToImage(command, upload, page, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &(VkBufferImageCopy){
            .bufferOffset = first * 4, .bufferRowLength = KIT_W,
            .imageSubresource = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1 },
            .imageOffset = { x, y, 0 }, .imageExtent = { w, h, 1 } });
        page_barrier(VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
                     VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT,
                     VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
        page_new = false;
    }
    vkCmdBeginRenderPass(command, &(VkRenderPassBeginInfo){
        .sType = VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO, .renderPass = pass, .framebuffer = frames[image],
        .renderArea = { { 0, 0 }, size } }, VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_GRAPHICS, page_pipeline);
    vkCmdBindDescriptorSets(command, VK_PIPELINE_BIND_POINT_GRAPHICS, page_layout, 0, 1, &set, 0, NULL);
    vkCmdDraw(command, 3, 1, 0, 0);
    vkCmdBindPipeline(command, VK_PIPELINE_BIND_POINT_GRAPHICS, cube_pipeline);
    vkCmdPushConstants(command, cube_layout, VK_SHADER_STAGE_VERTEX_BIT, 0, sizeof(angle), &angle);
    vkCmdDraw(command, 36, 1, 0, 0);
    vkCmdEndRenderPass(command);
    TRY(vkEndCommandBuffer(command));
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT;
    TRY(vkQueueSubmit(queue, 1, &(VkSubmitInfo){
        .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 1, .pWaitSemaphores = &ready,
        .pWaitDstStageMask = &stage, .commandBufferCount = 1, .pCommandBuffers = &command,
        .signalSemaphoreCount = 1, .pSignalSemaphores = &shown[image] }, idle));
    TRY(vkQueuePresentKHR(queue, &(VkPresentInfoKHR){
        .sType = VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, .waitSemaphoreCount = 1, .pWaitSemaphores = &shown[image],
        .swapchainCount = 1, .pSwapchains = &chain, .pImageIndices = &image }));
}

static void draw_page(void)
{
    kit_page("VULKAN");
    kit_text_cut(24, 80, 400, 2, KIT_TEXT, chip_name);
    kit_text(24, 106, 2, KIT_QUIET, driver);
    kit_text_wrap(24, 180, 390, 2, KIT_TEXT, "For ports that need Vulkan. They find it from build 22 on.");
    kit_text_wrap(24, 250, 390, 2, KIT_QUIET, "This is an experiment. Some games will not start, or draw wrong pictures.");
    kit_help("A RUN THE CHECKS   B BACK");
}

/* In a process of its own: what goes wrong there can't take this page along. */
static void run_checks(void)
{
    extern char **environ;
    int out[2], status = -1;
    pid_t child;
    char line[200], last[200] = "";
    posix_spawn_file_actions_t files;
    kit_status("CHECKING...");
    picture(0);
    vkDeviceWaitIdle(device);
    if (pipe(out))
        return;
    posix_spawn_file_actions_init(&files);
    posix_spawn_file_actions_adddup2(&files, out[1], 1);
    posix_spawn_file_actions_addclose(&files, out[0]);
    if (posix_spawn(&child, "bin/check", &files, NULL, (char *[]){ "check", "5", NULL }, environ))
        child = -1;
    posix_spawn_file_actions_destroy(&files);
    close(out[1]);
    FILE *said = fdopen(out[0], "r");
    while (said && fgets(line, sizeof(line), said)) {
        fputs(line, stdout);
        if (!strncmp(line, "BAD", 3) || !strncmp(line, "FAIL", 4))
            snprintf(last, sizeof(last), "%s", line + 5);
    }
    if (said)
        fclose(said);
    if (child > 0)
        waitpid(child, &status, 0);
    fflush(stdout);
    last[strcspn(last, "\n")] = 0;
    kit_status(!status ? "ALL CHECKS PASSED" : *last ? last : "THE CHECKS STOPPED");
}

int main(void)
{
    const char *home = getenv("HOME");
    char path[256];
    /* What a port gets from birdOS (tools/system/bird-app-run.h) */
    snprintf(path, sizeof(path), "%s/lib/driver.json", getenv("BIRD_APP") ? getenv("BIRD_APP") : ".");
    setenv("VK_DRIVER_FILES", path, 0);
    snprintf(path, sizeof(path), "%s/shaders", home ? home : "/tmp");
    setenv("PANVK_CACHE_DIR", path, 0);
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_GAMECONTROLLER))
        fail("SDL", 0);
    window = SDL_CreateWindow("Vulkan", 0, 0, KIT_W, KIT_H, SDL_WINDOW_VULKAN | SDL_WINDOW_FULLSCREEN_DESKTOP);
    if (!window)
        fail("window", 0);
    SDL_ShowCursor(SDL_DISABLE);
    kit_open_inside(NULL, NULL);
    open_vulkan();
    draw_page();

    Uint64 start = SDL_GetTicks64(), counted = start, moves = start + MOVE_MS;
    float angle = 0;
    for (int count = 0;;) {
        SDL_Event e;
        /* After ten seconds the cube rests, and nothing is drawn until a press. */
        bool moving = SDL_GetTicks64() < moves;
        while (moving ? SDL_PollEvent(&e) : SDL_WaitEvent(&e)) {
            if (e.type == SDL_QUIT)
                return 0;
            if (e.type == SDL_CONTROLLERDEVICEADDED)
                SDL_GameControllerOpen(e.cdevice.which);
            /* SDL names buttons by place: on this handheld A is right and B is below. */
            bool pad = e.type == SDL_CONTROLLERBUTTONDOWN;
            if (pad && e.cbutton.button == SDL_CONTROLLER_BUTTON_B)
                return 0;
            if (pad && e.cbutton.button == SDL_CONTROLLER_BUTTON_A)
                run_checks();
            if (pad || e.type == SDL_WINDOWEVENT) {
                Uint64 now = SDL_GetTicks64();
                if (!moving)
                    count = 0, counted = now;
                moves = now + MOVE_MS;
                moving = true;
            }
        }
        Uint64 now = SDL_GetTicks64();
        if (now - counted >= 1000) {
            char text[40];
            snprintf(text, sizeof(text), "%.0f PICTURES A SECOND", count * 1000.0 / (now - counted));
            puts(text);
            kit_fill(CUBE_X - 10, CUBE_Y + CUBE_SIZE + 10, KIT_W - CUBE_X + 10, 30, KIT_BACK);
            kit_text(CUBE_X - 4, CUBE_Y + CUBE_SIZE + 14, 2, KIT_QUIET, text);
            count = 0, counted = now;
        }
        picture(angle += 0.02f);
        count++;
    }
}
