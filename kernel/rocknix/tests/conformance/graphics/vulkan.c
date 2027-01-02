/* Original offscreen test of ordinary Vulkan 1.0 draw and copy commands.
 * Arguments: vertex SPIR-V, fragment SPIR-V, RGBA output (row zero first), optionally --second-pass.
 * Availability is detected before any scene operations; API errors during the
 * scene fail, rather than being interpreted as skips.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define VKCHECK(e) do { VkResult r_ = (e); if (r_ != VK_SUCCESS) { \
    fprintf(stderr, "%s: Vulkan result %d\n", #e, r_); exit(1); } } while (0)

static VkPhysicalDevice physical;
static VkDevice dev;
static VkQueue queue;
static VkCommandBuffer cmd;
static VkPipelineLayout layout;
static VkDescriptorSet sets[4];

struct Image { VkImage handle; VkDeviceMemory mem; VkImageView view; };
struct Buffer { VkBuffer handle; VkDeviceMemory mem; };
struct Paint { float rgba[4], uv[2], z; int32_t sampled; };
_Static_assert(sizeof(struct Paint) == 32, "shader push constant ABI");

static uint32_t memory_type(uint32_t bits, VkMemoryPropertyFlags flags) {
    VkPhysicalDeviceMemoryProperties p;
    vkGetPhysicalDeviceMemoryProperties(physical, &p);
    for (uint32_t i = 0; i < p.memoryTypeCount; ++i)
        if ((bits & (1u << i)) && (p.memoryTypes[i].propertyFlags & flags) == flags)
            return i;
    fprintf(stderr, "required memory type unavailable\n");
    exit(1);
}
static VkDeviceMemory alloc(VkMemoryRequirements req, VkMemoryPropertyFlags flags) {
    VkDeviceMemory mem;
    VkMemoryAllocateInfo info = { .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize = req.size, .memoryTypeIndex = memory_type(req.memoryTypeBits, flags) };
    VKCHECK(vkAllocateMemory(dev, &info, NULL, &mem));
    return mem;
}
static struct Image image(uint32_t w, uint32_t h, VkFormat format, VkImageUsageFlags usage,
                          VkImageAspectFlags aspect) {
    struct Image out = {0};
    VkImageCreateInfo info = { .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
        .imageType = VK_IMAGE_TYPE_2D, .format = format, .extent = {w,h,1},
        .mipLevels = 1, .arrayLayers = 1, .samples = VK_SAMPLE_COUNT_1_BIT,
        .tiling = VK_IMAGE_TILING_OPTIMAL, .usage = usage, .sharingMode = VK_SHARING_MODE_EXCLUSIVE,
        .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED };
    VKCHECK(vkCreateImage(dev, &info, NULL, &out.handle));
    VkMemoryRequirements req;
    vkGetImageMemoryRequirements(dev, out.handle, &req);
    out.mem = alloc(req, 0);
    VKCHECK(vkBindImageMemory(dev, out.handle, out.mem, 0));
    VkImageViewCreateInfo vi = { .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
        .image = out.handle, .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format,
        .subresourceRange = {aspect, 0, 1, 0, 1} };
    VKCHECK(vkCreateImageView(dev, &vi, NULL, &out.view));
    return out;
}
static struct Buffer buffer(VkDeviceSize n, VkBufferUsageFlags usage) {
    struct Buffer out = {0};
    VkBufferCreateInfo info = { .sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = n,
        .usage = usage, .sharingMode = VK_SHARING_MODE_EXCLUSIVE };
    VKCHECK(vkCreateBuffer(dev, &info, NULL, &out.handle));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev, out.handle, &req);
    out.mem = alloc(req, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    VKCHECK(vkBindBufferMemory(dev, out.handle, out.mem, 0));
    return out;
}
static void destroy_image(struct Image im) {
    vkDestroyImageView(dev, im.view, NULL);
    vkDestroyImage(dev, im.handle, NULL);
    vkFreeMemory(dev, im.mem, NULL);
}
static void destroy_buffer(struct Buffer b) {
    vkDestroyBuffer(dev, b.handle, NULL);
    vkFreeMemory(dev, b.mem, NULL);
}
static VkShaderModule shader(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f || fseek(f, 0, SEEK_END)) exit(1);
    long n = ftell(f);
    if (n <= 0 || n % 4 || fseek(f, 0, SEEK_SET)) exit(1);
    uint32_t *words = malloc((size_t)n);
    if (!words || fread(words, 1, (size_t)n, f) != (size_t)n || fclose(f)) exit(1);
    VkShaderModuleCreateInfo ci = { .sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = (size_t)n, .pCode = words };
    VkShaderModule s;
    VKCHECK(vkCreateShaderModule(dev, &ci, NULL, &s));
    free(words);
    return s;
}
static void image_barrier(VkImage im, VkAccessFlags src, VkAccessFlags dst,
                          VkImageLayout old, VkImageLayout next,
                          VkPipelineStageFlags from, VkPipelineStageFlags to) {
    VkImageMemoryBarrier b = { .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
        .srcAccessMask = src, .dstAccessMask = dst, .oldLayout = old, .newLayout = next,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .image = im, .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1} };
    vkCmdPipelineBarrier(cmd, from, to, 0, 0, NULL, 0, NULL, 1, &b);
}
static VkPipeline pipeline(VkRenderPass pass, VkShaderModule vert, VkShaderModule frag,
                           VkBool32 blend, VkBool32 depth) {
    VkPipelineShaderStageCreateInfo stages[2] = {
        { .sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage=VK_SHADER_STAGE_VERTEX_BIT,
          .module=vert, .pName="main" },
        { .sType=VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage=VK_SHADER_STAGE_FRAGMENT_BIT,
          .module=frag, .pName="main" } };
    VkPipelineVertexInputStateCreateInfo vi = {.sType=VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo in = {.sType=VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO,
        .topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
    VkViewport viewport = {0,0,8,8,0,1};
    VkPipelineViewportStateCreateInfo vs = {.sType=VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO,
        .viewportCount=1,.pViewports=&viewport,.scissorCount=1};
    VkPipelineRasterizationStateCreateInfo rs = {.sType=VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO,
        .polygonMode=VK_POLYGON_MODE_FILL,.cullMode=VK_CULL_MODE_NONE,
        .frontFace=VK_FRONT_FACE_COUNTER_CLOCKWISE,.lineWidth=1};
    VkPipelineMultisampleStateCreateInfo ms = {.sType=VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO,
        .rasterizationSamples=VK_SAMPLE_COUNT_1_BIT};
    VkPipelineDepthStencilStateCreateInfo ds = {.sType=VK_STRUCTURE_TYPE_PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO,
        .depthTestEnable=depth,.depthWriteEnable=depth,.depthCompareOp=VK_COMPARE_OP_LESS};
    VkPipelineColorBlendAttachmentState attachment = {
        .blendEnable=blend,.srcColorBlendFactor=VK_BLEND_FACTOR_SRC_ALPHA,
        .dstColorBlendFactor=VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,.colorBlendOp=VK_BLEND_OP_ADD,
        .srcAlphaBlendFactor=VK_BLEND_FACTOR_ONE,.dstAlphaBlendFactor=VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA,
        .alphaBlendOp=VK_BLEND_OP_ADD,
        .colorWriteMask=VK_COLOR_COMPONENT_R_BIT|VK_COLOR_COMPONENT_G_BIT|VK_COLOR_COMPONENT_B_BIT|VK_COLOR_COMPONENT_A_BIT};
    VkPipelineColorBlendStateCreateInfo bs = {.sType=VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO,
        .attachmentCount=1,.pAttachments=&attachment};
    VkDynamicState dynamic = VK_DYNAMIC_STATE_SCISSOR;
    VkPipelineDynamicStateCreateInfo dn = {.sType=VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO,
        .dynamicStateCount=1,.pDynamicStates=&dynamic};
    VkGraphicsPipelineCreateInfo ci = {.sType=VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO,
        .stageCount=2,.pStages=stages,.pVertexInputState=&vi,.pInputAssemblyState=&in,.pViewportState=&vs,
        .pRasterizationState=&rs,.pMultisampleState=&ms,.pDepthStencilState=&ds,.pColorBlendState=&bs,
        .pDynamicState=&dn,.layout=layout,.renderPass=pass};
    VkPipeline p;
    VKCHECK(vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1,&ci,NULL,&p));
    return p;
}
static void paint(int x, int y, uint32_t w, uint32_t h, struct Paint color) {
    VkRect2D rect = {{x,y},{w,h}};
    vkCmdSetScissor(cmd, 0, 1, &rect);
    vkCmdPushConstants(cmd, layout, VK_SHADER_STAGE_VERTEX_BIT|VK_SHADER_STAGE_FRAGMENT_BIT,
                       0, sizeof(color), &color);
    vkCmdDraw(cmd, 3, 1, 0, 0);
}
static void bind_tile(unsigned index) {
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, layout, 0, 1, &sets[index], 0, NULL);
}
int main(int argc, char **argv) {
    if (argc != 4 && (argc != 5 || strcmp(argv[4], "--second-pass"))) return 2;
    int second_pass = argc == 5;
    VkApplicationInfo ai = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName="Original offscreen graphics diagnostic",.apiVersion=VK_API_VERSION_1_0};
    VkInstanceCreateInfo ii = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&ai};
    VkInstance instance;
    VkResult init = vkCreateInstance(&ii,NULL,&instance);
    if (init == VK_ERROR_INCOMPATIBLE_DRIVER) {
        puts("SKIP: Vulkan driver unavailable"); return 77;
    }
    if (init != VK_SUCCESS) { fprintf(stderr,"vkCreateInstance: %d\n",init); return 1; }
    uint32_t n = 0, family = UINT32_MAX;
    VKCHECK(vkEnumeratePhysicalDevices(instance,&n,NULL));
    if (!n) {
        puts("SKIP: no Vulkan physical device");
        vkDestroyInstance(instance,NULL); return 77;
    }
    VkPhysicalDevice *devices = calloc(n,sizeof(*devices));
    if (!devices) return 1;
    VKCHECK(vkEnumeratePhysicalDevices(instance,&n,devices));
    for (uint32_t i=0;i<n && family==UINT32_MAX;i++) {
        uint32_t qn=0;
        vkGetPhysicalDeviceQueueFamilyProperties(devices[i],&qn,NULL);
        VkQueueFamilyProperties *qs=calloc(qn,sizeof(*qs));
        if (!qs && qn) return 1;
        vkGetPhysicalDeviceQueueFamilyProperties(devices[i],&qn,qs);
        for (uint32_t q=0;q<qn;q++) {
            if (qs[q].queueCount && (qs[q].queueFlags & VK_QUEUE_GRAPHICS_BIT)) {
                physical=devices[i]; family=q; break;
            }
        }
        free(qs);
    }
    free(devices);
    if (family==UINT32_MAX) {
        puts("SKIP: no graphics queue"); vkDestroyInstance(instance,NULL); return 77;
    }
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(physical,&props);
    printf("Vulkan renderer: %s\n",props.deviceName);
    float priority=1;
    VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=family,.queueCount=1,.pQueuePriorities=&priority};
    VkDeviceCreateInfo di={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi};
    VKCHECK(vkCreateDevice(physical,&di,NULL,&dev));
    vkGetDeviceQueue(dev,family,0,&queue);

    const VkFormat fmt=VK_FORMAT_R8G8B8A8_UNORM, depthfmt=VK_FORMAT_D16_UNORM;
    struct Image color=image(8,8,fmt,VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT
        |(second_pass ? VK_IMAGE_USAGE_SAMPLED_BIT : 0),VK_IMAGE_ASPECT_COLOR_BIT);
    struct Image depth=image(8,8,depthfmt,VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT,VK_IMAGE_ASPECT_DEPTH_BIT);
    struct Image tile=image(2,2,fmt,VK_IMAGE_USAGE_SAMPLED_BIT|VK_IMAGE_USAGE_TRANSFER_DST_BIT,VK_IMAGE_ASPECT_COLOR_BIT);
    struct Buffer upload=buffer(16,VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
    struct Buffer readback=buffer(256,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    static const uint8_t texels[16]={255,0,0,255, 0,255,0,255, 0,0,255,255, 255,255,255,255};
    void *mapped;
    VKCHECK(vkMapMemory(dev,upload.mem,0,16,0,&mapped));
    memcpy(mapped,texels,16); vkUnmapMemory(dev,upload.mem);
    VkAttachmentDescription attachments[2]={
        {.format=fmt,.samples=VK_SAMPLE_COUNT_1_BIT,.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR,
         .storeOp=VK_ATTACHMENT_STORE_OP_STORE,.stencilLoadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE,
         .stencilStoreOp=VK_ATTACHMENT_STORE_OP_DONT_CARE,
         .initialLayout=VK_IMAGE_LAYOUT_UNDEFINED,.finalLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL},
        {.format=depthfmt,.samples=VK_SAMPLE_COUNT_1_BIT,.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR,
         .storeOp=VK_ATTACHMENT_STORE_OP_DONT_CARE,.stencilLoadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE,
         .stencilStoreOp=VK_ATTACHMENT_STORE_OP_DONT_CARE,
         .initialLayout=VK_IMAGE_LAYOUT_UNDEFINED,.finalLayout=VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL}};
    VkAttachmentReference cref={0,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL},dref={1,VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub={.pipelineBindPoint=VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount=1,.pColorAttachments=&cref,.pDepthStencilAttachment=&dref};
    VkRenderPassCreateInfo rp={.sType=VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO,
        .attachmentCount=2,.pAttachments=attachments,.subpassCount=1,.pSubpasses=&sub};
    VkRenderPass pass;
    VKCHECK(vkCreateRenderPass(dev,&rp,NULL,&pass));
    VkImageView views[]={color.view,depth.view};
    VkFramebufferCreateInfo fi={.sType=VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO,.renderPass=pass,
        .attachmentCount=2,.pAttachments=views,.width=8,.height=8,.layers=1};
    VkFramebuffer fb;
    VKCHECK(vkCreateFramebuffer(dev,&fi,NULL,&fb));
    struct Image target={0}, target_depth={0};
    VkFramebuffer second_fb=VK_NULL_HANDLE;
    if (second_pass) {
        target=image(8,8,fmt,VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT,VK_IMAGE_ASPECT_COLOR_BIT);
        target_depth=image(8,8,depthfmt,VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT,VK_IMAGE_ASPECT_DEPTH_BIT);
        VkImageView final_views[]={target.view,target_depth.view};
        fi.pAttachments=final_views;
        VKCHECK(vkCreateFramebuffer(dev,&fi,NULL,&second_fb));
    }
    VkDescriptorSetLayoutBinding binding={.binding=0,.descriptorType=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,
        .descriptorCount=1,.stageFlags=VK_SHADER_STAGE_FRAGMENT_BIT};
    VkDescriptorSetLayoutCreateInfo sli={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO,
        .bindingCount=1,.pBindings=&binding};
    VkDescriptorSetLayout sl;
    VKCHECK(vkCreateDescriptorSetLayout(dev,&sli,NULL,&sl));
    VkPushConstantRange pr={VK_SHADER_STAGE_VERTEX_BIT|VK_SHADER_STAGE_FRAGMENT_BIT,0,sizeof(struct Paint)};
    VkPipelineLayoutCreateInfo li={.sType=VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount=1,.pSetLayouts=&sl,.pushConstantRangeCount=1,.pPushConstantRanges=&pr};
    VKCHECK(vkCreatePipelineLayout(dev,&li,NULL,&layout));
    uint32_t set_count=second_pass?4:2;
    VkDescriptorPoolSize size={VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,set_count};
    VkDescriptorPoolCreateInfo dpi={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets=set_count,.poolSizeCount=1,.pPoolSizes=&size};
    VkDescriptorPool pool;
    VKCHECK(vkCreateDescriptorPool(dev,&dpi,NULL,&pool));
    VkDescriptorSetLayout sls[4]={sl,sl,sl,sl};
    VkDescriptorSetAllocateInfo sai={.sType=VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
        .descriptorPool=pool,.descriptorSetCount=set_count,.pSetLayouts=sls};
    VKCHECK(vkAllocateDescriptorSets(dev,&sai,sets));
    VkSampler samplers[2];
    for (unsigned i=0;i<2;i++) {
        VkFilter filter=i?VK_FILTER_LINEAR:VK_FILTER_NEAREST;
        VkSamplerCreateInfo si={.sType=VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO,.magFilter=filter,.minFilter=filter,
            .mipmapMode=VK_SAMPLER_MIPMAP_MODE_NEAREST,.addressModeU=VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,
            .addressModeV=VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE,.addressModeW=VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE};
        VKCHECK(vkCreateSampler(dev,&si,NULL,&samplers[i]));
    }
    for (uint32_t i=0;i<set_count;i++) {
        VkDescriptorImageInfo img={samplers[i%2],i<2?tile.view:color.view,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
        VkWriteDescriptorSet wr={.sType=VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,.dstSet=sets[i],
            .descriptorCount=1,.descriptorType=VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER,.pImageInfo=&img};
        vkUpdateDescriptorSets(dev,1,&wr,0,NULL);
    }
    VkShaderModule vert=shader(argv[1]),frag=shader(argv[2]);
    VkPipeline plain=pipeline(pass,vert,frag,VK_FALSE,VK_FALSE);
    VkPipeline blended=pipeline(pass,vert,frag,VK_TRUE,VK_FALSE);
    VkPipeline depthtest=pipeline(pass,vert,frag,VK_FALSE,VK_TRUE);
    VkCommandPoolCreateInfo pci={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=family};
    VkCommandPool commands;
    VKCHECK(vkCreateCommandPool(dev,&pci,NULL,&commands));
    VkCommandBufferAllocateInfo cai={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=commands,
        .level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
    VKCHECK(vkAllocateCommandBuffers(dev,&cai,&cmd));
    VkCommandBufferBeginInfo bi={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    VKCHECK(vkBeginCommandBuffer(cmd,&bi));
    image_barrier(tile.handle,0,VK_ACCESS_TRANSFER_WRITE_BIT,VK_IMAGE_LAYOUT_UNDEFINED,
        VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);
    VkBufferImageCopy region={.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1},.imageExtent={2,2,1}};
    vkCmdCopyBufferToImage(cmd,upload.handle,tile.handle,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,1,&region);
    image_barrier(tile.handle,VK_ACCESS_TRANSFER_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
        VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);

    VkClearValue clears[2]={ {.color={{0,0,0,1}}},{.depthStencil={1,0}} };
    VkRenderPassBeginInfo ri={.sType=VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO,.renderPass=pass,.framebuffer=fb,
        .renderArea={{0,0},{8,8}},.clearValueCount=2,.pClearValues=clears};
    vkCmdBeginRenderPass(cmd,&ri,VK_SUBPASS_CONTENTS_INLINE);
    vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,plain);
    bind_tile(0);
    paint(1,1,2,2,(struct Paint){.rgba={1,0,0,1}});
    paint(4,0,4,4,(struct Paint){.rgba={0,0,1,1}});
    vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,blended);
    paint(4,0,4,4,(struct Paint){.rgba={1,0,0,.5}});
    vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,depthtest);
    paint(0,4,4,4,(struct Paint){.rgba={0,0,1,1},.z=.75});
    paint(0,4,4,4,(struct Paint){.rgba={0,1,0,1},.z=.25});
    paint(0,4,4,4,(struct Paint){.rgba={1,0,0,1},.z=.5});
    vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,plain);
    paint(4,4,1,2,(struct Paint){.uv={.25,.25},.sampled=1});
    paint(5,4,1,2,(struct Paint){.uv={.75,.25},.sampled=1});
    paint(4,6,1,2,(struct Paint){.uv={.25,.75},.sampled=1});
    paint(5,6,1,2,(struct Paint){.uv={.75,.75},.sampled=1});
    bind_tile(1);
    paint(6,4,2,4,(struct Paint){.uv={.5,.5},.sampled=1});
    vkCmdEndRenderPass(cmd);
    VkImage read_image=color.handle;
    if (second_pass) {
        // Order the first colour attachment's writes before second-pass
        // sampling, with the source no longer bound as an attachment.
        image_barrier(color.handle,VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,VK_ACCESS_SHADER_READ_BIT,
            VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
            VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT);
        ri.framebuffer=second_fb;
        vkCmdBeginRenderPass(cmd,&ri,VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,plain);
        bind_tile(2);
        paint(0,0,8,8,(struct Paint){.sampled=2});
        bind_tile(3);
        paint(0,0,1,1,(struct Paint){.uv={.125,.25},.sampled=1});
        vkCmdEndRenderPass(cmd);
        read_image=target.handle;
    }
    image_barrier(read_image,VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,VK_ACCESS_TRANSFER_READ_BIT,
        VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
        VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT);
    region.imageExtent=(VkExtent3D){8,8,1};
    vkCmdCopyImageToBuffer(cmd,read_image,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,readback.handle,1,&region);
    VkBufferMemoryBarrier ready={.sType=VK_STRUCTURE_TYPE_BUFFER_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.dstAccessMask=VK_ACCESS_HOST_READ_BIT,
        .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,
        .buffer=readback.handle,.size=VK_WHOLE_SIZE};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,0,NULL,1,&ready,0,NULL);
    VKCHECK(vkEndCommandBuffer(cmd));
    VkSubmitInfo submit={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.commandBufferCount=1,.pCommandBuffers=&cmd};
    VKCHECK(vkQueueSubmit(queue,1,&submit,VK_NULL_HANDLE));
    VKCHECK(vkQueueWaitIdle(queue));
    VKCHECK(vkMapMemory(dev,readback.mem,0,256,0,&mapped));
    FILE *out=fopen(argv[3],"wb");
    if (!out || fwrite(mapped,1,256,out)!=256 || fclose(out)) return 1;
    vkUnmapMemory(dev,readback.mem);

    vkDestroyCommandPool(dev,commands,NULL);
    vkDestroyPipeline(dev,plain,NULL);
    vkDestroyPipeline(dev,blended,NULL);
    vkDestroyPipeline(dev,depthtest,NULL);
    vkDestroyShaderModule(dev,vert,NULL);
    vkDestroyShaderModule(dev,frag,NULL);
    vkDestroyDescriptorPool(dev,pool,NULL);
    for (unsigned i=0;i<2;i++) vkDestroySampler(dev,samplers[i],NULL);
    vkDestroyPipelineLayout(dev,layout,NULL);
    vkDestroyDescriptorSetLayout(dev,sl,NULL);
    if (second_pass) {
        vkDestroyFramebuffer(dev,second_fb,NULL);
        destroy_image(target); destroy_image(target_depth);
    }
    vkDestroyFramebuffer(dev,fb,NULL);
    vkDestroyRenderPass(dev,pass,NULL);
    destroy_image(color); destroy_image(depth); destroy_image(tile);
    destroy_buffer(upload); destroy_buffer(readback);
    vkDestroyDevice(dev,NULL); vkDestroyInstance(instance,NULL);
    return 0;
}
