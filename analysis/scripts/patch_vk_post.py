"""Toolkit patch (d3d8_vk.c/.h): presentation effects.
The title's picture reached the window by one vkCmdBlitImage. A host program can now put one or two fragment shaders
of its own in between (d3d8_vk_set_post): a scaling pass, from the picture into an image the size of the picture's
place in the window, and a final pass from there (or straight from the picture) into the window. That is how the PS5
port does FSR 1 (EASU, then RCAS), sharpening alone and its CRT look. The shaders are GLSL, compiled when first
needed; when one does not compile or anything cannot be made, the picture is copied as before. Without a call nothing
changes.
Usage: patch_vk_post.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])
def patch(rel, pairs):
    p = root / rel; b = p.read_bytes(); crlf = b"\r\n" in b
    s = b.decode("utf8").replace("\r\n", "\n")
    for a, c in pairs:
        assert s.count(a) == 1, (rel, s.count(a), a[:80]); s = s.replace(a, c)
    p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))

BLOCK = r'''/* ── [post] Presentation effects ───────────────────────────────────────
 * Between the title's picture and the window, a host program can put one or
 * two fragment shaders of its own (d3d8_vk_set_post): a scaling pass, from the
 * picture into an image the size of the picture's place in the window, and a
 * final pass from there (or straight from the picture) into the window. An
 * upscaler, sharpening, a CRT look. Each is the body of a GLSL fragment shader
 * with this in front of it. */
static const char s_post_head[] =
    "#version 450\n"
    "layout(push_constant) uniform PostBlock {\n"
    "    vec4 src;      /* the picture read: width, height, 1/width, 1/height */\n"
    "    vec4 dst;      /* the picture written: the same four */\n"
    "    vec4 org;      /* x, y of the written picture's corner; the frame number; the title's own height in lines */\n"
    "    vec4 p0, p1;   /* the host's numbers */\n"
    "} post;\n"
    "layout(set = 0, binding = 0) uniform sampler2D tex;\n"
    "layout(location = 0) out vec4 color;\n"
    "#line 1\n";
static const char s_post_vs[] =
    "#version 450\n"
    "void main() { gl_Position = vec4(gl_VertexIndex == 2 ? 3.0 : -1.0, gl_VertexIndex == 1 ? 3.0 : -1.0, 0.0, 1.0); }\n";
static const char s_post_copy[] =
    "void main() { color = vec4(texture(tex, (gl_FragCoord.xy - post.org.xy) * post.dst.zw).rgb, 1.0); }\n";

typedef struct { float src[4], dst[4], org[4], p[8]; } PostPush;
static struct {
    char *scale_src, *final_src;        /* what the host asked for, the head in front; NULL for none */
    float p[8];
    int on, failed;
    unsigned gen, made_gen;             /* the request, and the one the pipelines were built for */
    shaderc_compile_options_t glsl;
    VkSampler sampler;
    VkDescriptorSetLayout dsl;
    VkPipelineLayout pl;
    VkDescriptorPool pool;
    VkDescriptorSet set[3];             /* reading the picture, the ramped picture, the scaled picture */
    VkImageView set_view[3];
    VkRenderPass mid_pass, out_pass;
    VkFormat out_fmt;
    VkShaderModule vs, scale_fs, final_fs;
    VkPipeline scale_pipe, final_pipe;
    VkImage mid;
    VkDeviceMemory mid_mem;
    VkImageView mid_view;
    VkFramebuffer mid_fb;
    uint32_t mid_w, mid_h;
    VkImageView out_view[8];
    VkFramebuffer out_fb[8];
    uint32_t frame;
} s_post;

static char *post_text(const char *body)
{
    size_t a = sizeof s_post_head - 1, b = strlen(body);
    char *s = malloc(a + b + 1);
    if (s) {
        memcpy(s, s_post_head, a);
        memcpy(s + a, body, b + 1);
    }
    return s;
}

void d3d8_vk_set_post(const D3D8VkPost *post)
{
    char *scale = NULL, *final = NULL;
    int same;

    if (post && (post->scale_fs || post->final_fs)) {
        if (post->scale_fs)
            scale = post_text(post->scale_fs);
        final = post_text(post->final_fs ? post->final_fs : s_post_copy);
    }
    same = (!scale == !s_post.scale_src) && (!final == !s_post.final_src)
        && (!scale || !strcmp(scale, s_post.scale_src)) && (!final || !strcmp(final, s_post.final_src));
    if (post)
        memcpy(s_post.p, post->p, sizeof s_post.p);
    if (same) {                         /* only the numbers changed */
        free(scale);
        free(final);
        return;
    }
    free(s_post.scale_src);
    free(s_post.final_src);
    s_post.scale_src = scale;
    s_post.final_src = final;
    s_post.on = final != NULL;
    s_post.failed = 0;
    s_post.gen++;
}

/* The size of the picture's place in the window, 0 by 0 while there is no window. */
void d3d8_vk_get_window(unsigned *width, unsigned *height)
{
    VkOffset3D dst[2];
    unsigned w = 0, h = 0;

    if (vk.swap && vk.swap_ext.width && vk.swap_ext.height) {
        present_rect(vk.swap_ext.width, vk.swap_ext.height, dst);
        w = (unsigned)(dst[1].x - dst[0].x);
        h = (unsigned)(dst[1].y - dst[0].y);
    }
    if (width)  *width = w;
    if (height) *height = h;
}

/* The views of the window's images; with the swap chain (the device is idle). */
static void post_release_out(void)
{
    unsigned i;
    for (i = 0; i < 8; i++) {
        if (s_post.out_fb[i])   vkDestroyFramebuffer(vk.dev, s_post.out_fb[i], NULL);
        if (s_post.out_view[i]) vkDestroyImageView(vk.dev, s_post.out_view[i], NULL);
        s_post.out_fb[i] = VK_NULL_HANDLE;
        s_post.out_view[i] = VK_NULL_HANDLE;
    }
}

static void post_release_mid(void)
{
    if (s_post.mid_fb)   vkDestroyFramebuffer(vk.dev, s_post.mid_fb, NULL);
    if (s_post.mid_view) vkDestroyImageView(vk.dev, s_post.mid_view, NULL);
    if (s_post.mid)      vkDestroyImage(vk.dev, s_post.mid, NULL);
    if (s_post.mid_mem)  vkFreeMemory(vk.dev, s_post.mid_mem, NULL);
    s_post.mid_fb = VK_NULL_HANDLE; s_post.mid_view = VK_NULL_HANDLE;
    s_post.mid = VK_NULL_HANDLE; s_post.mid_mem = VK_NULL_HANDLE;
    s_post.mid_w = s_post.mid_h = 0;
    s_post.set_view[2] = VK_NULL_HANDLE;
}

/* The target was made again: its views are other views now, even where the handle is the same. */
static void post_forget_views(void)
{
    s_post.set_view[0] = s_post.set_view[1] = VK_NULL_HANDLE;
}

static void post_release_pipes(void)
{
    if (s_post.scale_pipe) vkDestroyPipeline(vk.dev, s_post.scale_pipe, NULL);
    if (s_post.final_pipe) vkDestroyPipeline(vk.dev, s_post.final_pipe, NULL);
    if (s_post.scale_fs)   vkDestroyShaderModule(vk.dev, s_post.scale_fs, NULL);
    if (s_post.final_fs)   vkDestroyShaderModule(vk.dev, s_post.final_fs, NULL);
    if (s_post.out_pass)   vkDestroyRenderPass(vk.dev, s_post.out_pass, NULL);
    s_post.scale_pipe = VK_NULL_HANDLE; s_post.final_pipe = VK_NULL_HANDLE;
    s_post.scale_fs = VK_NULL_HANDLE; s_post.final_fs = VK_NULL_HANDLE;
    s_post.out_pass = VK_NULL_HANDLE;
}

static VkShaderModule post_module(const char *glsl, int vertex, const char *name)
{
    shaderc_compilation_result_t res;
    VkShaderModuleCreateInfo ci = { VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO };
    VkShaderModule m = VK_NULL_HANDLE;

    if (!s_post.glsl) {
        s_post.glsl = shaderc_compile_options_initialize();
        shaderc_compile_options_set_source_language(s_post.glsl, shaderc_source_language_glsl);
    }
    res = shaderc_compile_into_spv(vk.sc, glsl, strlen(glsl),
                                   vertex ? shaderc_vertex_shader : shaderc_fragment_shader,
                                   name, "main", s_post.glsl);
    if (shaderc_result_get_compilation_status(res) != shaderc_compilation_status_success) {
        LOG("%s did not compile: %.900s", name, shaderc_result_get_error_message(res));
    } else {
        ci.codeSize = shaderc_result_get_length(res);
        ci.pCode = (const uint32_t *)shaderc_result_get_bytes(res);
        if (vkCreateShaderModule(vk.dev, &ci, NULL, &m) != VK_SUCCESS)
            m = VK_NULL_HANDLE;
    }
    shaderc_result_release(res);
    return m;
}

/* A pass with one colour attachment that is cleared (or not kept) and left in `final`. */
static VkRenderPass post_pass(VkFormat format, int clear, VkImageLayout final)
{
    VkAttachmentDescription att;
    VkAttachmentReference ref = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    VkSubpassDescription sub;
    VkRenderPassCreateInfo rpci = { VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO };
    VkRenderPass pass = VK_NULL_HANDLE;

    memset(&att, 0, sizeof att);
    att.format = format;
    att.samples = VK_SAMPLE_COUNT_1_BIT;
    att.loadOp = clear ? VK_ATTACHMENT_LOAD_OP_CLEAR : VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    att.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    att.stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE;
    att.stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE;
    att.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    att.finalLayout = final;
    memset(&sub, 0, sizeof sub);
    sub.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    sub.colorAttachmentCount = 1;
    sub.pColorAttachments = &ref;
    rpci.attachmentCount = 1;
    rpci.pAttachments = &att;
    rpci.subpassCount = 1;
    rpci.pSubpasses = &sub;
    if (vkCreateRenderPass(vk.dev, &rpci, NULL, &pass) != VK_SUCCESS)
        return VK_NULL_HANDLE;
    return pass;
}

static VkPipeline post_pipe(VkRenderPass pass, VkShaderModule fs)
{
    VkGraphicsPipelineCreateInfo ci = { VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO };
    VkPipelineShaderStageCreateInfo st[2];
    VkPipelineVertexInputStateCreateInfo vi = { VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO };
    VkPipelineInputAssemblyStateCreateInfo ia = { VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO };
    VkPipelineViewportStateCreateInfo vps = { VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO };
    VkPipelineRasterizationStateCreateInfo rs = { VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO };
    VkPipelineMultisampleStateCreateInfo ms = { VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO };
    VkPipelineColorBlendStateCreateInfo cb = { VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO };
    VkPipelineDynamicStateCreateInfo dy = { VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO };
    VkPipelineColorBlendAttachmentState catt;
    VkDynamicState dyn[2] = { VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR };
    VkPipeline pipe = VK_NULL_HANDLE;

    memset(st, 0, sizeof st);
    st[0].sType = st[1].sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    st[0].stage = VK_SHADER_STAGE_VERTEX_BIT;
    st[0].module = s_post.vs;
    st[0].pName = "main";
    st[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT;
    st[1].module = fs;
    st[1].pName = "main";
    ia.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    vps.viewportCount = 1;
    vps.scissorCount = 1;
    rs.polygonMode = VK_POLYGON_MODE_FILL;
    rs.cullMode = VK_CULL_MODE_NONE;
    rs.lineWidth = 1.0f;
    ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;
    memset(&catt, 0, sizeof catt);
    catt.colorWriteMask = 0xF;
    cb.attachmentCount = 1;
    cb.pAttachments = &catt;
    dy.dynamicStateCount = 2;
    dy.pDynamicStates = dyn;
    ci.stageCount = 2;
    ci.pStages = st;
    ci.pVertexInputState = &vi;
    ci.pInputAssemblyState = &ia;
    ci.pViewportState = &vps;
    ci.pRasterizationState = &rs;
    ci.pMultisampleState = &ms;
    ci.pColorBlendState = &cb;
    ci.pDynamicState = &dy;
    ci.layout = s_post.pl;
    ci.renderPass = pass;
    if (vkCreateGraphicsPipelines(vk.dev, VK_NULL_HANDLE, 1, &ci, NULL, &pipe) != VK_SUCCESS)
        return VK_NULL_HANDLE;
    return pipe;
}

/* Everything the passes need, for the request and the window's format as they are now. */
static int post_build(void)
{
    if (s_post.failed)
        return 0;
    if (s_post.final_pipe && s_post.made_gen == s_post.gen && s_post.out_fmt == vk.swap_fmt)
        return 1;
    VKC(vkDeviceWaitIdle(vk.dev));
    post_release_pipes();
    post_release_out();
    if (!s_post.scale_src)
        post_release_mid();
    s_post.failed = 1;                  /* until it is all there */
    if (!s_post.sampler) {
        VkSamplerCreateInfo si = { VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO };
        VkDescriptorSetLayoutBinding b;
        VkDescriptorSetLayoutCreateInfo dlci = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO };
        VkPipelineLayoutCreateInfo plci = { VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO };
        VkPushConstantRange pc = { VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof(PostPush) };
        VkDescriptorPoolSize ps = { VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 3 };
        VkDescriptorPoolCreateInfo dpci = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO };
        VkDescriptorSetAllocateInfo ai = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO };
        VkDescriptorSetLayout layouts[3];

        si.magFilter = si.minFilter = VK_FILTER_LINEAR;
        si.mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST;
        si.addressModeU = si.addressModeV = si.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
        si.maxLod = 0.25f;
        if (vkCreateSampler(vk.dev, &si, NULL, &s_post.sampler) != VK_SUCCESS) {
            s_post.sampler = VK_NULL_HANDLE;
            return 0;
        }
        memset(&b, 0, sizeof b);
        b.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
        b.descriptorCount = 1;
        b.stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
        dlci.bindingCount = 1;
        dlci.pBindings = &b;
        plci.setLayoutCount = 1;
        plci.pSetLayouts = &s_post.dsl;
        plci.pushConstantRangeCount = 1;
        plci.pPushConstantRanges = &pc;
        dpci.maxSets = 3;
        dpci.poolSizeCount = 1;
        dpci.pPoolSizes = &ps;
        if (vkCreateDescriptorSetLayout(vk.dev, &dlci, NULL, &s_post.dsl) != VK_SUCCESS
                || vkCreatePipelineLayout(vk.dev, &plci, NULL, &s_post.pl) != VK_SUCCESS
                || vkCreateDescriptorPool(vk.dev, &dpci, NULL, &s_post.pool) != VK_SUCCESS)
            return 0;
        layouts[0] = layouts[1] = layouts[2] = s_post.dsl;
        ai.descriptorPool = s_post.pool;
        ai.descriptorSetCount = 3;
        ai.pSetLayouts = layouts;
        if (vkAllocateDescriptorSets(vk.dev, &ai, s_post.set) != VK_SUCCESS)
            return 0;
        s_post.mid_pass = post_pass(VK_FORMAT_R8G8B8A8_UNORM, 0, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
        s_post.vs = post_module(s_post_vs, 1, "post_vs");
        if (!s_post.mid_pass || !s_post.vs)
            return 0;
    }
    s_post.out_pass = post_pass(vk.swap_fmt, 1, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    if (!s_post.out_pass)
        return 0;
    if (s_post.scale_src) {
        s_post.scale_fs = post_module(s_post.scale_src, 0, "post_scale_fs");
        if (s_post.scale_fs)
            s_post.scale_pipe = post_pipe(s_post.mid_pass, s_post.scale_fs);
        if (!s_post.scale_pipe)
            goto failed;
    }
    s_post.final_fs = post_module(s_post.final_src, 0, "post_final_fs");
    if (s_post.final_fs)
        s_post.final_pipe = post_pipe(s_post.out_pass, s_post.final_fs);
    if (!s_post.final_pipe)
        goto failed;
    s_post.made_gen = s_post.gen;
    s_post.out_fmt = vk.swap_fmt;
    s_post.failed = 0;
    LOG("presentation effects on: %s", s_post.scale_src ? "a scaling pass and a final pass" : "one pass");
    return 1;
failed:
    post_release_pipes();
    LOG("the presentation effects could not be built; the picture is copied to the window as before");
    return 0;
}

static int post_view(int which, VkImageView view)
{
    VkDescriptorImageInfo ii;
    VkWriteDescriptorSet w = { VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET };

    if (s_post.set_view[which] == view)
        return 1;
    VKC(vkDeviceWaitIdle(vk.dev));      /* a frame in flight may be reading the set */
    ii.sampler = s_post.sampler;
    ii.imageView = view;
    ii.imageLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
    w.dstSet = s_post.set[which];
    w.descriptorCount = 1;
    w.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER;
    w.pImageInfo = &ii;
    vkUpdateDescriptorSets(vk.dev, 1, &w, 0, NULL);
    s_post.set_view[which] = view;
    return 1;
}

static int post_mid(uint32_t w, uint32_t h)
{
    VkFramebufferCreateInfo fbci = { VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO };

    if (s_post.mid && s_post.mid_w == w && s_post.mid_h == h)
        return 1;
    VKC(vkDeviceWaitIdle(vk.dev));
    post_release_mid();
    if (!image_make(w, h, VK_FORMAT_R8G8B8A8_UNORM,
                    VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
                    VK_IMAGE_ASPECT_COLOR_BIT, &s_post.mid, &s_post.mid_mem, &s_post.mid_view))
        return 0;
    fbci.renderPass = s_post.mid_pass;
    fbci.attachmentCount = 1;
    fbci.pAttachments = &s_post.mid_view;
    fbci.width = w;
    fbci.height = h;
    fbci.layers = 1;
    if (vkCreateFramebuffer(vk.dev, &fbci, NULL, &s_post.mid_fb) != VK_SUCCESS) {
        s_post.mid_fb = VK_NULL_HANDLE;
        post_release_mid();
        return 0;
    }
    s_post.mid_w = w;
    s_post.mid_h = h;
    return 1;
}

static int post_out(uint32_t image)
{
    VkImageViewCreateInfo vi = { VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO };
    VkFramebufferCreateInfo fbci = { VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO };

    if (image >= 8)
        return 0;
    if (s_post.out_fb[image])
        return 1;
    vi.image = vk.swap_img[image];
    vi.viewType = VK_IMAGE_VIEW_TYPE_2D;
    vi.format = vk.swap_fmt;
    vi.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    vi.subresourceRange.levelCount = 1;
    vi.subresourceRange.layerCount = 1;
    if (vkCreateImageView(vk.dev, &vi, NULL, &s_post.out_view[image]) != VK_SUCCESS) {
        s_post.out_view[image] = VK_NULL_HANDLE;
        return 0;
    }
    fbci.renderPass = s_post.out_pass;
    fbci.attachmentCount = 1;
    fbci.pAttachments = &s_post.out_view[image];
    fbci.width = vk.swap_ext.width;
    fbci.height = vk.swap_ext.height;
    fbci.layers = 1;
    if (vkCreateFramebuffer(vk.dev, &fbci, NULL, &s_post.out_fb[image]) != VK_SUCCESS) {
        s_post.out_fb[image] = VK_NULL_HANDLE;
        return 0;
    }
    return 1;
}

static void post_pass_draw(VkPipeline pipe, VkDescriptorSet set, const PostPush *push,
                           float x, float y, float w, float h)
{
    VkViewport vp;
    VkRect2D sc;

    vp.x = x; vp.y = y;
    vp.width = w; vp.height = h;
    vp.minDepth = 0.0f; vp.maxDepth = 1.0f;
    sc.offset.x = (int32_t)x; sc.offset.y = (int32_t)y;
    sc.extent.width = (uint32_t)w; sc.extent.height = (uint32_t)h;
    vkCmdSetViewport(vk.cmd, 0, 1, &vp);
    vkCmdSetScissor(vk.cmd, 0, 1, &sc);
    vkCmdBindPipeline(vk.cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, pipe);
    vkCmdBindDescriptorSets(vk.cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, s_post.pl, 0, 1, &set, 0, NULL);
    vkCmdPushConstants(vk.cmd, s_post.pl, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof *push, push);
    vkCmdDraw(vk.cmd, 3, 1, 0, 0);
}

static void post_size(float v[4], uint32_t w, uint32_t h)
{
    v[0] = (float)w; v[1] = (float)h;
    v[2] = 1.0f / (float)w; v[3] = 1.0f / (float)h;
}

/* The picture `from` (a transfer source) through the host's passes into the
 * window's image, which is left a transfer destination with black around the
 * picture, as the copy leaves it. Returns 0 when there is nothing to do or it
 * cannot be done: the caller copies. */
static int post_draw(uint32_t image, VkImage from)
{
    VkRenderPassBeginInfo rp = { VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO };
    VkClearValue black;
    VkOffset3D dst[2];
    PostPush push;
    uint32_t w, h;
    int which = from == vk.final ? 1 : 0;
    VkImageView view = from == vk.color ? vk.color_view : from == vk.final ? vk.final_view : VK_NULL_HANDLE;

    if (!s_post.on || !view || !from || !vk.tw || !vk.th || !post_build())
        return 0;
    present_rect(vk.swap_ext.width, vk.swap_ext.height, dst);
    w = (uint32_t)(dst[1].x - dst[0].x);
    h = (uint32_t)(dst[1].y - dst[0].y);
    if (!w || !h || !post_out(image) || (s_post.scale_pipe && !post_mid(w, h)))
        return 0;
    post_view(which, view);
    if (s_post.scale_pipe)
        post_view(2, s_post.mid_view);
    memset(&push, 0, sizeof push);
    memcpy(push.p, s_post.p, sizeof push.p);
    push.org[2] = (float)(s_post.frame++ & 0xFFFF);
    push.org[3] = (float)vk.lh;
    image_layout(vk.cmd, from, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
    post_size(push.src, vk.tw, vk.th);
    post_size(push.dst, w, h);
    if (s_post.scale_pipe) {
        rp.renderPass = s_post.mid_pass;
        rp.framebuffer = s_post.mid_fb;
        rp.renderArea.extent.width = w;
        rp.renderArea.extent.height = h;
        vkCmdBeginRenderPass(vk.cmd, &rp, VK_SUBPASS_CONTENTS_INLINE);
        post_pass_draw(s_post.scale_pipe, s_post.set[which], &push, 0.0f, 0.0f, (float)w, (float)h);
        vkCmdEndRenderPass(vk.cmd);     /* leaves it to be read */
        post_size(push.src, w, h);
    }
    memset(&black, 0, sizeof black);
    black.color.float32[3] = 1.0f;
    push.org[0] = (float)dst[0].x;
    push.org[1] = (float)dst[0].y;
    rp.renderPass = s_post.out_pass;
    rp.framebuffer = s_post.out_fb[image];
    rp.renderArea.extent = vk.swap_ext;
    rp.clearValueCount = 1;
    rp.pClearValues = &black;
    vkCmdBeginRenderPass(vk.cmd, &rp, VK_SUBPASS_CONTENTS_INLINE);
    post_pass_draw(s_post.final_pipe, s_post.set[s_post.scale_pipe ? 2 : which], &push,
                   (float)dst[0].x, (float)dst[0].y, (float)w, (float)h);
    vkCmdEndRenderPass(vk.cmd);         /* leaves the window's image a transfer destination */
    image_layout(vk.cmd, from, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    vk.bound_pipe = VK_NULL_HANDLE;
    vk.bound_set = VK_NULL_HANDLE;
    return 1;
}

'''

patch("src/d3d/d3d8_vk.c", [
("""/* The title's picture `from` (a transfer source, vk.tw x vk.th) into the
 * window's image: black around it, the overlay on top.""", BLOCK + """/* The title's picture `from` (a transfer source, vk.tw x vk.th) into the
 * window's image: black around it, the overlay on top."""),
("""    memset(&black, 0, sizeof black);
    black.float32[3] = 1.0f;
    image_layout(vk.cmd, vk.swap_img[image], VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    vkCmdClearColorImage(vk.cmd, vk.swap_img[image], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                         &black, 1, &range);
    memset(&blit, 0, sizeof blit);
    blit.srcSubresource.aspectMask = blit.dstSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    blit.srcSubresource.layerCount = blit.dstSubresource.layerCount = 1;
    blit.srcOffsets[1].x = (int32_t)vk.tw;
    blit.srcOffsets[1].y = (int32_t)vk.th;
    blit.srcOffsets[1].z = 1;
    present_rect(vk.swap_ext.width, vk.swap_ext.height, blit.dstOffsets);
    vkCmdBlitImage(vk.cmd, from, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                   vk.swap_img[image], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit,
                   s_linear ? VK_FILTER_LINEAR : VK_FILTER_NEAREST);
    s_blur_src = from;
""", """    if (!post_draw(image, from)) {      /* [post] the host's passes, or the plain copy */
    memset(&black, 0, sizeof black);
    black.float32[3] = 1.0f;
    image_layout(vk.cmd, vk.swap_img[image], VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    vkCmdClearColorImage(vk.cmd, vk.swap_img[image], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                         &black, 1, &range);
    memset(&blit, 0, sizeof blit);
    blit.srcSubresource.aspectMask = blit.dstSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    blit.srcSubresource.layerCount = blit.dstSubresource.layerCount = 1;
    blit.srcOffsets[1].x = (int32_t)vk.tw;
    blit.srcOffsets[1].y = (int32_t)vk.th;
    blit.srcOffsets[1].z = 1;
    present_rect(vk.swap_ext.width, vk.swap_ext.height, blit.dstOffsets);
    vkCmdBlitImage(vk.cmd, from, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                   vk.swap_img[image], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &blit,
                   s_linear ? VK_FILTER_LINEAR : VK_FILTER_NEAREST);
    }
    s_blur_src = from;
"""),
("""    VKC(vkDeviceWaitIdle(vk.dev));
    overlay_release();
    if (vkGetPhysicalDeviceSurfaceCapabilitiesKHR""", """    VKC(vkDeviceWaitIdle(vk.dev));
    overlay_release();
    post_release_out();                 /* [post] */
    if (vkGetPhysicalDeviceSurfaceCapabilitiesKHR"""),
("""    ring_free(&vk.gamma_ubo);
    s_gamma_tried = 0;
    s_gamma_dirty = 1;
""", """    ring_free(&vk.gamma_ubo);
    s_gamma_tried = 0;
    s_gamma_dirty = 1;
    post_forget_views();                /* [post] */
"""),
("""    if (!image_make(vk.tw, vk.th, VK_FORMAT_R8G8B8A8_UNORM,
                    VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                    VK_IMAGE_ASPECT_COLOR_BIT, &vk.final, &vk.final_mem, &vk.final_view)""", """    if (!image_make(vk.tw, vk.th, VK_FORMAT_R8G8B8A8_UNORM,
                    VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT
                    | VK_IMAGE_USAGE_SAMPLED_BIT,       /* [post] read by the host's passes */
                    VK_IMAGE_ASPECT_COLOR_BIT, &vk.final, &vk.final_mem, &vk.final_view)"""),
])
patch("src/d3d/d3d8_vk.h", [
("""/* DXT textures kept compressed on the GPU (on, the default, where the device can)""", """/* [post] Presentation effects: one or two fragment shaders of the host's between the title's picture and the window.
 * scale_fs, when given, draws the picture into an image the size of its place in the window; final_fs draws from
 * there (or, without scale_fs, from the picture) into the window; final_fs NULL with a scale_fs is a plain copy.
 * Each is the body of a GLSL 4.50 fragment shader (void main and what it needs) that writes `color` and reads
 *   sampler2D tex            the picture read (linear, clamped)
 *   post.src, post.dst       the picture read and the one written: width, height, 1/width, 1/height
 *   post.org                 x, y of the written picture's corner (subtract from gl_FragCoord.xy); the frame number;
 *                            the title's own height in lines (480)
 *   post.p0, post.p1         the eight numbers given here
 * NULL, or both sources NULL, takes them away. From the thread that draws, between frames. A shader that does not
 * compile is reported once and the picture is copied as before. */
typedef struct D3D8VkPost {
    const char *scale_fs;
    const char *final_fs;
    float p[8];
} D3D8VkPost;
void d3d8_vk_set_post(const D3D8VkPost *post);
/* The size of the picture's place in the window (what a scaling pass draws to), 0 by 0 while there is no window. */
void d3d8_vk_get_window(unsigned *width, unsigned *height);

/* DXT textures kept compressed on the GPU (on, the default, where the device can)"""),
])
print("patched")
