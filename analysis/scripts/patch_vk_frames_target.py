"""Toolkit patch (d3d8_vk.c, d3d8_vk.h): the Vulkan device draws without waiting for the GPU, at any height, with MSAA.

1. Two frames in flight. Every frame ended with a wait for the GPU to finish it, so the thread that translates the
   title's drawing stood still while the GPU worked. Now each of two sets holds what a frame writes (commands,
   descriptor sets, vertex, index, constant and upload space); a frame is waited for when its set comes round again,
   or when its picture is read back. RECOMP_VK_FRAMES=1 keeps one set, =0 waits after every frame as before.
2. The picture's height is any number of lines (d3d8_vk_set_target), not only the title's own times 1 to 4:
   480, 720, 1080, 1440, 2160.
3. Multisampling (2 or 4 samples a pixel): the title draws into multisampled colour and depth; the picture is
   resolved when it is shown, copied to a texture or read back.
4. d3d8_vk_set_target also works after the device exists (a launcher changes it before the title starts): the target,
   its pass and the pipelines are made again. If the device has no room, fewer samples, then fewer lines.
5. d3d8_vk_gpu_wait_ms: the time the drawing thread did wait for the GPU, for a frame counter.

Apply after patch_vk_parity.py. Usage: patch_vk_frames_target.py <toolkit>"""
import sys, pathlib
root = pathlib.Path(sys.argv[1])
p = root / "src/d3d/d3d8_vk.c"; s = p.read_text(encoding="utf8")
assert "\r" not in s and "FrameCtx" not in s, "already applied?"

def one(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:90]); s = s.replace(a, b)
def span(start, end, new):
    """Replace from start (inclusive) to end (exclusive)."""
    global s
    assert s.count(start) == 1, (s.count(start), start[:90]); i = s.index(start); j = s.index(end, i); s = s[:i] + new + s[j:]

one("static unsigned s_render_scale = 1;\n", """static unsigned s_render_scale = 1;
/* [target] The picture's height in lines (0: the title's own times the render scale) and its samples a pixel. */
static unsigned s_want_lines, s_want_samples = 1;
""")

# ---- state
one("    VkImage        color, depth;\n    VkDeviceMemory color_mem, depth_mem;\n    VkImageView    color_view, depth_view;\n",
    """    VkImage        color, depth;
    VkDeviceMemory color_mem, depth_mem;
    VkImageView    color_view, depth_view;
    /* [target] With more than one sample a pixel the title draws into these, and color is what they resolve to. */
    uint32_t       samples;
    VkImage        mcolor, mdepth;
    VkDeviceMemory mcolor_mem, mdepth_mem;
    VkImageView    mcolor_view, mdepth_view;
    int            color_stale;     /* drawn into since color was resolved */
""")
one("    VkSemaphore     acquired;       /* signalled when a swap-chain image is ours */\n",
    "    VkSemaphore     acquired;       /* signalled when a swap-chain image is ours */\n"
    "    VkSemaphore     rendered;       /* signalled when the frame that fills it is drawn */\n")
one("    Retired  retired[1024];\n    int      retired_n;\n\n", "")
one("static IDirect3DDevice8 g_device;\nstatic int g_device_made;\n", """static IDirect3DDevice8 g_device;
static int g_device_made;

/* [frames] What one frame writes. There are two sets, used in turn: vk.pool, cmd, cmd_up, fence, acquired, rendered,
 * dpool, vtx, idx, ubo and stage are the current set's. */
#define FRAMES 2
typedef struct {
    VkCommandPool    pool;
    VkCommandBuffer  cmd, cmd_up;
    VkFence          fence;
    VkSemaphore      acquired, rendered;
    VkDescriptorPool dpool;
    Ring             vtx, idx, ubo, stage;
    Retired          retired[1024];     /* images replaced while this frame was recorded */
    int              retired_n;
    int              pending;           /* handed to the GPU and not waited for yet */
} FrameCtx;
static FrameCtx s_fc[FRAMES];
static int s_fi, s_frames = FRAMES, s_frames_block;
static uint64_t g_fence_wait_ticks, g_acquire_ticks, g_present_ticks;   /* time spent waiting for the GPU, for the 2 s line */
static uint64_t g_gpu_wait_ticks;                                       /* the same wait, for d3d8_vk_gpu_wait_ms */
""")

# ---- images with samples
one("static uint32_t s_image_layers = 1;         /* layers of the next image_make_levels */\n",
    "static uint32_t s_image_layers = 1;         /* layers of the next image_make_levels */\n"
    "static uint32_t s_image_samples = 1;        /* and its samples a pixel */\n")
one("    uint32_t layers = s_image_layers;       /* 6 = a cube */\n\n    s_image_layers = 1;\n",
    "    uint32_t layers = s_image_layers;       /* 6 = a cube */\n    uint32_t samples = s_image_samples;\n\n"
    "    s_image_layers = 1;\n    s_image_samples = 1;\n")
one("    ii.samples = VK_SAMPLE_COUNT_1_BIT;\n    ii.tiling = VK_IMAGE_TILING_OPTIMAL;\n",
    "    ii.samples = (VkSampleCountFlagBits)samples;\n    ii.tiling = VK_IMAGE_TILING_OPTIMAL;\n")

# ---- retire, frames
span("static void retire(VkImage img, VkDeviceMemory mem, VkImageView view)\n",
     "/* Space in a ring, flushing the frame so far when it is full.",
     r'''static void retire(VkImage img, VkDeviceMemory mem, VkImageView view)
{
    FrameCtx *f = &s_fc[s_fi];
    if (!img)
        return;
    if (f->retired_n < (int)(sizeof f->retired / sizeof f->retired[0])) {
        Retired *r = &f->retired[f->retired_n++];
        r->img = img; r->mem = mem; r->view = view;
    }
    /* Past that the image leaks rather than being destroyed while a command
     * buffer may still name it; a frame does not replace a thousand textures. */
}

/* ── Frames ────────────────────────────────────────────────────────────── */

/* [frames] The frame this set last recorded is finished: wait if the GPU still has it, then let go of the images
 * that were replaced while it was recorded (frames finish in order, so nothing earlier names them either). */
static void frame_ctx_wait(FrameCtx *f)
{
    int i;
    if (f->pending) {
        LARGE_INTEGER a, b;
        QueryPerformanceCounter(&a);
        VKC(vkWaitForFences(vk.dev, 1, &f->fence, VK_TRUE, UINT64_MAX));
        QueryPerformanceCounter(&b);
        g_fence_wait_ticks += (uint64_t)(b.QuadPart - a.QuadPart);
        g_gpu_wait_ticks += (uint64_t)(b.QuadPart - a.QuadPart);
        f->pending = 0;
    }
    for (i = 0; i < f->retired_n; i++) {
        vkDestroyImageView(vk.dev, f->retired[i].view, NULL);
        vkDestroyImage(vk.dev, f->retired[i].img, NULL);
        vkFreeMemory(vk.dev, f->retired[i].mem, NULL);
    }
    f->retired_n = 0;
}

static void frame_begin(void)
{
    VkCommandBufferBeginInfo bi = { VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO };
    FrameCtx *f;

    if (vk.frame_open)
        return;
    /* The other set: its frame went to the GPU a whole frame ago and is nearly always done. */
    s_fi = (s_fi + 1) % s_frames;
    f = &s_fc[s_fi];
    frame_ctx_wait(f);
    vk.pool = f->pool; vk.cmd = f->cmd; vk.cmd_up = f->cmd_up; vk.fence = f->fence;
    vk.acquired = f->acquired; vk.rendered = f->rendered; vk.dpool = f->dpool;
    vk.vtx = f->vtx; vk.idx = f->idx; vk.ubo = f->ubo; vk.stage = f->stage;
    VKC(vkResetCommandPool(vk.dev, vk.pool, 0));
    VKC(vkResetDescriptorPool(vk.dev, vk.dpool, 0));
    bi.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    VKC(vkBeginCommandBuffer(vk.cmd, &bi));
    VKC(vkBeginCommandBuffer(vk.cmd_up, &bi));
    vk.vtx.at = vk.idx.at = vk.ubo.at = vk.stage.at = 0;
    vk.frame_open = 1;
    vk.in_pass = 0;
    vk.bound_pipe = VK_NULL_HANDLE;
    vk.bound_set = VK_NULL_HANDLE;
    vk.consts_frame_valid = 0;
    vk.frame++;
}

static void pass_begin(void)
{
    VkRenderPassBeginInfo rp = { VK_STRUCTURE_TYPE_RENDER_PASS_BEGIN_INFO };
    VkViewport vp;

    frame_begin();
    if (vk.in_pass)
        return;
    rp.renderPass = vk.pass;
    rp.framebuffer = vk.fb;
    rp.renderArea.extent.width = vk.tw;
    rp.renderArea.extent.height = vk.th;
    vkCmdBeginRenderPass(vk.cmd, &rp, VK_SUBPASS_CONTENTS_INLINE);
    /* The shaders produce Direct3D clip space, y up. A viewport with a
     * negative height turns that the right way for Vulkan. */
    vp.x = 0.0f; vp.y = (float)vk.th;
    vp.width = (float)vk.tw; vp.height = -(float)vk.th;
    vp.minDepth = 0.0f; vp.maxDepth = 1.0f;
    vkCmdSetViewport(vk.cmd, 0, 1, &vp);
    vk.in_pass = 1;
    vk.color_stale = 1;
    vk.bound_pipe = VK_NULL_HANDLE;
    vk.bound_set = VK_NULL_HANDLE;
    vk.scissor_dirty = 1;
}

static void pass_end(void)
{
    if (vk.in_pass) {
        vkCmdEndRenderPass(vk.cmd);
        vk.in_pass = 0;
    }
}

/* [target] vk.color as the picture stands: with multisampling, what has been drawn is resolved into it. Before
 * anything reads vk.color; a frame is open. */
static void color_resolve(void)
{
    VkImageResolve r;

    if (vk.samples <= 1 || !vk.color_stale)
        return;
    pass_end();
    image_layout(vk.cmd, vk.mcolor, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    image_layout(vk.cmd, vk.color, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    memset(&r, 0, sizeof r);
    r.srcSubresource.aspectMask = r.dstSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT;
    r.srcSubresource.layerCount = r.dstSubresource.layerCount = 1;
    r.extent.width = vk.tw; r.extent.height = vk.th; r.extent.depth = 1;
    vkCmdResolveImage(vk.cmd, vk.mcolor, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                      vk.color, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &r);
    image_layout(vk.cmd, vk.color, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    image_layout(vk.cmd, vk.mcolor, VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    vk.color_stale = 0;
}

/* Hand the frame's commands to the GPU. Uploads first: they were recorded apart so they need not interrupt the
 * render pass. `wait`: the swap-chain image's semaphore; `signal`: the one the present waits for; `block`: the caller
 * reads the result back, so wait for it here. */
static void frame_submit_ex(VkSemaphore wait, VkSemaphore signal, int block)
{
    VkSubmitInfo si = { VK_STRUCTURE_TYPE_SUBMIT_INFO };
    VkCommandBuffer cbs[2];
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_TRANSFER_BIT;

    if (!vk.frame_open)
        return;
    pass_end();
    VKC(vkEndCommandBuffer(vk.cmd_up));
    VKC(vkEndCommandBuffer(vk.cmd));
    cbs[0] = vk.cmd_up;
    cbs[1] = vk.cmd;
    si.commandBufferCount = 2;
    si.pCommandBuffers = cbs;
    if (wait) {
        si.waitSemaphoreCount = 1;
        si.pWaitSemaphores = &wait;
        si.pWaitDstStageMask = &stage;
    }
    if (signal) {
        si.signalSemaphoreCount = 1;
        si.pSignalSemaphores = &signal;
    }
    VKC(vkResetFences(vk.dev, 1, &vk.fence));
    VKC(vkQueueSubmit(vk.queue, 1, &si, vk.fence));
    s_fc[s_fi].pending = 1;
    vk.frame_open = 0;
    if (block || s_frames_block)
        frame_ctx_wait(&s_fc[s_fi]);
}

static void frame_submit_wait(VkSemaphore wait) { frame_submit_ex(wait, VK_NULL_HANDLE, 1); }
static void frame_submit(void) { frame_submit_ex(VK_NULL_HANDLE, VK_NULL_HANDLE, 0); }

''')

# ---- pipelines: the target's samples (the first of the two is pipeline_make's; the other is the gamma pass's)
a = "    ms.rasterizationSamples = VK_SAMPLE_COUNT_1_BIT;\n"
assert s.count(a) == 2
s = s.replace(a, "    ms.rasterizationSamples = (VkSampleCountFlagBits)(vk.samples ? vk.samples : 1);\n", 1)

# ---- readers of vk.color
one("    frame_begin();\n    pass_end();\n    image_layout(vk.cmd, vk.color, VK_IMAGE_ASPECT_COLOR_BIT,\n"
    "                 VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);\n    memset(&region, 0, sizeof region);\n",
    "    frame_begin();\n    pass_end();\n    color_resolve();\n    image_layout(vk.cmd, vk.color, VK_IMAGE_ASPECT_COLOR_BIT,\n"
    "                 VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);\n    memset(&region, 0, sizeof region);\n")
one("    frame_submit();\n    if (!b->pixels)\n", "    frame_submit_wait(VK_NULL_HANDLE);\n    if (!b->pixels)\n")
one("    frame_begin();\n    pass_end();\n    fresh = !t->img;\n", "    frame_begin();\n    pass_end();\n    color_resolve();\n    fresh = !t->img;\n")

# ---- present
one("static void present_image(uint32_t image)\n{\n    VkPresentInfoKHR pi = { VK_STRUCTURE_TYPE_PRESENT_INFO_KHR };\n    LARGE_INTEGER qa, qb;\n    VkResult r;\n\n",
    "static void present_image(uint32_t image, VkSemaphore wait)\n{\n    VkPresentInfoKHR pi = { VK_STRUCTURE_TYPE_PRESENT_INFO_KHR };\n    LARGE_INTEGER qa, qb;\n    VkResult r;\n\n"
    "    if (wait) {\n        pi.waitSemaphoreCount = 1;\n        pi.pWaitSemaphores = &wait;\n    }\n")
one("    frame_submit_wait(vk.acquired);\n    present_image(image);\n", "    frame_submit_wait(vk.acquired);\n    present_image(image, VK_NULL_HANDLE);\n")
one("    frame_begin();\n    pass_end();\n\n    if (vk.surface && !vk.swap)\n", "    frame_begin();\n    pass_end();\n    color_resolve();\n\n    if (vk.surface && !vk.swap)\n")
one("    frame_submit_wait(have ? vk.acquired : VK_NULL_HANDLE);\n    if (shot && s_shot_pending)\n        shot_write();\n    if (have) {\n        present_image(image);\n",
    "    /* [frames] The GPU draws this frame while the next is recorded; the present waits for it there. */\n"
    "    frame_submit_ex(have ? vk.acquired : VK_NULL_HANDLE, have ? vk.rendered : VK_NULL_HANDLE, shot && s_shot_pending);\n"
    "    if (shot && s_shot_pending)\n        shot_write();\n    if (have) {\n        present_image(image, vk.rendered);\n")
one("static uint64_t g_fence_wait_ticks, g_acquire_ticks, g_present_ticks;   /* time spent waiting for the GPU, for the 2 s line */\nstatic void frame_submit_wait", "static void frame_submit_wait", 0)

# ---- the gamma pass can be made again
one("    static int tried;\n    VkAttachmentDescription att;\n", "    VkAttachmentDescription att;\n")
one("    if (tried)\n        return 0;\n    tried = 1;\n", "    if (s_gamma_tried)\n        return 0;\n    s_gamma_tried = 1;\n")
one("static int gamma_make(void)\n{\n", "static int s_gamma_tried;\nstatic int gamma_make(void)\n{\n")

# ---- the target, and resources_make
span("static int resources_make(void)\n{\n", "    vk.sc = shaderc_compiler_initialize();\n", r'''/* ── The target ────────────────────────────────────────────────────────── */

static void ring_free(Ring *r)
{
    if (r->buf) vkDestroyBuffer(vk.dev, r->buf, NULL);
    if (r->mem) vkFreeMemory(vk.dev, r->mem, NULL);
    memset(r, 0, sizeof *r);
}

static void image_free(VkImage *img, VkDeviceMemory *mem, VkImageView *view)
{
    if (*view) vkDestroyImageView(vk.dev, *view, NULL);
    if (*img)  vkDestroyImage(vk.dev, *img, NULL);
    if (*mem)  vkFreeMemory(vk.dev, *mem, NULL);
    *view = VK_NULL_HANDLE; *img = VK_NULL_HANDLE; *mem = VK_NULL_HANDLE;
}

/* A few commands now, outside any frame, with the device idle. */
static VkCommandBuffer once_begin(void)
{
    VkCommandBufferBeginInfo bi = { VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO };
    VKC(vkResetCommandPool(vk.dev, s_fc[0].pool, 0));
    bi.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    VKC(vkBeginCommandBuffer(s_fc[0].cmd, &bi));
    return s_fc[0].cmd;
}

static void once_end(void)
{
    VkSubmitInfo si = { VK_STRUCTURE_TYPE_SUBMIT_INFO };
    VKC(vkEndCommandBuffer(s_fc[0].cmd));
    si.commandBufferCount = 1;
    si.pCommandBuffers = &s_fc[0].cmd;
    VKC(vkResetFences(vk.dev, 1, &s_fc[0].fence));
    VKC(vkQueueSubmit(vk.queue, 1, &si, s_fc[0].fence));
    VKC(vkWaitForFences(vk.dev, 1, &s_fc[0].fence, VK_TRUE, UINT64_MAX));
}

/* The picture's size from what was asked for: a height in lines, or the title's own times the render scale. */
static void target_size(void)
{
    vk.scale = s_scaling ? s_render_scale : 1;
    if (s_scaling && s_want_lines >= 240 && s_want_lines <= 4320) {
        vk.th = s_want_lines;
        if (s_canvas_num && s_canvas_den
                && (unsigned long long)s_canvas_num * vk.lh > (unsigned long long)s_canvas_den * vk.lw)
            vk.tw = (uint32_t)((((unsigned long long)vk.th * s_canvas_num + s_canvas_den / 2) / s_canvas_den + 1) & ~1ull);
        else
            vk.tw = (uint32_t)(((unsigned long long)vk.lw * vk.th + vk.lh / 2) / vk.lh);
        vk.scale = (vk.th + vk.lh / 2) / vk.lh;
        if (!vk.scale)
            vk.scale = 1;
    } else {
        vk.tw = s_scaling ? d3d8_canvas_width(vk.lw, vk.lh, vk.scale, s_canvas_num, s_canvas_den)
                          : vk.lw * vk.scale;
        vk.th = vk.lh * vk.scale;
    }
}

static void target_free(void)
{
    uint32_t i;

    for (i = 0; i < PIPE_SLOTS; i++)
        if (vk.pipes[i].used && vk.pipes[i].pipe)
            vkDestroyPipeline(vk.dev, vk.pipes[i].pipe, NULL);
    memset(vk.pipes, 0, sizeof vk.pipes);
    vk.bound_pipe = VK_NULL_HANDLE;
    if (vk.fb)   vkDestroyFramebuffer(vk.dev, vk.fb, NULL);
    if (vk.pass) vkDestroyRenderPass(vk.dev, vk.pass, NULL);
    vk.fb = VK_NULL_HANDLE;
    vk.pass = VK_NULL_HANDLE;
    image_free(&vk.color, &vk.color_mem, &vk.color_view);
    image_free(&vk.depth, &vk.depth_mem, &vk.depth_view);
    image_free(&vk.mcolor, &vk.mcolor_mem, &vk.mcolor_view);
    image_free(&vk.mdepth, &vk.mdepth_mem, &vk.mdepth_view);
    /* the gamma pass draws into a picture of the target's size: made again when next wanted */
    if (vk.gamma_pipe) vkDestroyPipeline(vk.dev, vk.gamma_pipe, NULL);
    if (vk.gamma_fb)   vkDestroyFramebuffer(vk.dev, vk.gamma_fb, NULL);
    if (vk.gamma_pass) vkDestroyRenderPass(vk.dev, vk.gamma_pass, NULL);
    if (vk.gamma_pool) vkDestroyDescriptorPool(vk.dev, vk.gamma_pool, NULL);
    if (vk.gamma_pl)   vkDestroyPipelineLayout(vk.dev, vk.gamma_pl, NULL);
    if (vk.gamma_dsl)  vkDestroyDescriptorSetLayout(vk.dev, vk.gamma_dsl, NULL);
    vk.gamma_pipe = VK_NULL_HANDLE; vk.gamma_fb = VK_NULL_HANDLE; vk.gamma_pass = VK_NULL_HANDLE;
    vk.gamma_pool = VK_NULL_HANDLE; vk.gamma_pl = VK_NULL_HANDLE; vk.gamma_dsl = VK_NULL_HANDLE;
    vk.gamma_set = VK_NULL_HANDLE;
    image_free(&vk.final, &vk.final_mem, &vk.final_view);
    ring_free(&vk.gamma_ubo);
    s_gamma_tried = 0;
    s_gamma_dirty = 1;
    ring_free(&vk.readback);
}

/* Colour and depth at vk.tw x vk.th with s_want_samples a pixel (or as many as the device has), their pass and
 * framebuffer, and the space a picture is read back into. 0 when the device has no room. */
static int target_make(void)
{
    VkAttachmentDescription att[2];
    VkAttachmentReference cref = { 0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL };
    VkAttachmentReference dref = { 1, VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL };
    VkSubpassDescription sub;
    VkRenderPassCreateInfo rpci = { VK_STRUCTURE_TYPE_RENDER_PASS_CREATE_INFO };
    VkFramebufferCreateInfo fbci = { VK_STRUCTURE_TYPE_FRAMEBUFFER_CREATE_INFO };
    VkImageAspectFlags daspect = VK_IMAGE_ASPECT_DEPTH_BIT | VK_IMAGE_ASPECT_STENCIL_BIT;
    VkImageSubresourceRange range = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 };
    VkPhysicalDeviceProperties props;
    VkSampleCountFlags have;
    VkClearColorValue zero;
    VkImageView views[2];
    VkCommandBuffer cb;
    int i, ok;

    vkGetPhysicalDeviceProperties(vk.phys, &props);
    have = props.limits.framebufferColorSampleCounts & props.limits.framebufferDepthSampleCounts
         & props.limits.framebufferStencilSampleCounts;
    vk.samples = s_want_samples;
    while (vk.samples > 1 && !(have & vk.samples))
        vk.samples >>= 1;
    if (vk.samples < 1)
        vk.samples = 1;

    ok = image_make(vk.tw, vk.th, VK_FORMAT_R8G8B8A8_UNORM,
                    VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT
                    | VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
                    VK_IMAGE_ASPECT_COLOR_BIT, &vk.color, &vk.color_mem, &vk.color_view);
    if (ok && vk.samples > 1) {
        s_image_samples = vk.samples;
        ok = image_make(vk.tw, vk.th, VK_FORMAT_R8G8B8A8_UNORM,
                        VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT
                        | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
                        VK_IMAGE_ASPECT_COLOR_BIT, &vk.mcolor, &vk.mcolor_mem, &vk.mcolor_view);
        s_image_samples = vk.samples;
        ok = ok && image_make(vk.tw, vk.th, vk.depth_fmt, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT,
                              daspect, &vk.mdepth, &vk.mdepth_mem, &vk.mdepth_view);
        s_image_samples = 1;
    } else if (ok) {
        ok = image_make(vk.tw, vk.th, vk.depth_fmt, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT,
                        daspect, &vk.depth, &vk.depth_mem, &vk.depth_view);
    }
    if (!ok)
        return 0;

    memset(att, 0, sizeof att);
    att[0].format = VK_FORMAT_R8G8B8A8_UNORM;
    att[1].format = vk.depth_fmt;
    for (i = 0; i < 2; i++) {
        att[i].samples = (VkSampleCountFlagBits)vk.samples;
        att[i].loadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
        att[i].storeOp = VK_ATTACHMENT_STORE_OP_STORE;
        att[i].stencilLoadOp = VK_ATTACHMENT_LOAD_OP_LOAD;
        att[i].stencilStoreOp = VK_ATTACHMENT_STORE_OP_STORE;
    }
    att[0].initialLayout = att[0].finalLayout = VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL;
    att[1].initialLayout = att[1].finalLayout = VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL;
    memset(&sub, 0, sizeof sub);
    sub.pipelineBindPoint = VK_PIPELINE_BIND_POINT_GRAPHICS;
    sub.colorAttachmentCount = 1;
    sub.pColorAttachments = &cref;
    sub.pDepthStencilAttachment = &dref;
    rpci.attachmentCount = 2;
    rpci.pAttachments = att;
    rpci.subpassCount = 1;
    rpci.pSubpasses = &sub;
    if (vkCreateRenderPass(vk.dev, &rpci, NULL, &vk.pass) != VK_SUCCESS) {
        vk.pass = VK_NULL_HANDLE;
        return 0;
    }
    views[0] = vk.samples > 1 ? vk.mcolor_view : vk.color_view;
    views[1] = vk.samples > 1 ? vk.mdepth_view : vk.depth_view;
    fbci.renderPass = vk.pass;
    fbci.attachmentCount = 2;
    fbci.pAttachments = views;
    fbci.width = vk.tw;
    fbci.height = vk.th;
    fbci.layers = 1;
    if (vkCreateFramebuffer(vk.dev, &fbci, NULL, &vk.fb) != VK_SUCCESS) {
        vk.fb = VK_NULL_HANDLE;
        return 0;
    }
    if (!ring_make(&vk.readback, (VkDeviceSize)vk.tw * vk.th * 4, VK_BUFFER_USAGE_TRANSFER_DST_BIT))
        return 0;

    /* Into the layouts the render pass expects, the colour cleared to nothing. */
    memset(&zero, 0, sizeof zero);
    cb = once_begin();
    image_layout(cb, vk.color, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                 VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
    vkCmdClearColorImage(cb, vk.color, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &zero, 1, &range);
    image_layout(cb, vk.color, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                 VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
    if (vk.samples > 1) {
        image_layout(cb, vk.mcolor, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                     VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
        vkCmdClearColorImage(cb, vk.mcolor, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &zero, 1, &range);
        image_layout(cb, vk.mcolor, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                     VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL);
        image_layout(cb, vk.mdepth, daspect, VK_IMAGE_LAYOUT_UNDEFINED,
                     VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL);
    } else {
        image_layout(cb, vk.depth, daspect, VK_IMAGE_LAYOUT_UNDEFINED,
                     VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL);
    }
    once_end();
    vk.color_stale = 0;
    return 1;
}

/* The target as asked for, or the nearest the device has room for: fewer samples first, then fewer lines. */
static int target_make_fitting(void)
{
    for (;;) {
        target_size();
        if (target_make())
            return 1;
        target_free();
        if (s_want_samples > 1) {
            LOG("no room for a %ux%u picture with %u samples a pixel: trying %u", vk.tw, vk.th, s_want_samples,
                s_want_samples / 2);
            s_want_samples /= 2;
        } else if (s_want_lines > 1080) {
            unsigned fewer = s_want_lines > 1440 ? 1440 : 1080;
            LOG("no room for a %ux%u picture: trying %u lines", vk.tw, vk.th, fewer);
            s_want_lines = fewer;
        } else {
            return 0;
        }
    }
}

void d3d8_vk_set_target(unsigned lines, unsigned samples)
{
    int i;

    s_want_lines = lines;
    s_want_samples = samples >= 4 ? 4 : samples >= 2 ? 2 : 1;
    if (!vk.ready)
        return;                         /* the device is made with it */
    target_size();
    if (vk.tw == s_made_w && vk.th == s_made_h && vk.samples == s_want_samples)
        return;
    if (vk.frame_open)
        frame_submit();
    VKC(vkDeviceWaitIdle(vk.dev));
    for (i = 0; i < FRAMES; i++)
        frame_ctx_wait(&s_fc[i]);
    target_free();
    if (!target_make_fitting()) {
        LOG("the picture could not be made again at %u lines", lines);
        vk.ready = 0;
        return;
    }
    s_made_w = vk.tw; s_made_h = vk.th;
    LOG("the picture is now %ux%u, %u sample%s a pixel", vk.tw, vk.th, vk.samples, vk.samples == 1 ? "" : "s");
}

void d3d8_vk_get_target(unsigned *width, unsigned *height, unsigned *samples)
{
    if (width)   *width = vk.tw;
    if (height)  *height = vk.th;
    if (samples) *samples = vk.samples ? vk.samples : 1;
}

double d3d8_vk_gpu_wait_ms(void)
{
    LARGE_INTEGER f;
    double ms;
    QueryPerformanceFrequency(&f);
    ms = (double)g_gpu_wait_ticks * 1000.0 / (double)f.QuadPart;
    g_gpu_wait_ticks = 0;
    return ms;
}

static int resources_make(void)
{
    VkCommandPoolCreateInfo pci = { VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO };
    VkCommandBufferAllocateInfo cai = { VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO };
    VkFenceCreateInfo fci = { VK_STRUCTURE_TYPE_FENCE_CREATE_INFO };
    VkSemaphoreCreateInfo sci = { VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO };
    VkDescriptorSetLayoutBinding b[3 + 2 * STAGES];
    VkDescriptorSetLayoutCreateInfo dlci = { VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO };
    VkPipelineLayoutCreateInfo plci = { VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO };
    VkDescriptorPoolSize ps[3];
    VkDescriptorPoolCreateInfo dpci = { VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO };
    VkFormatProperties fp;
    int i;

    /* 24-bit depth with stencil is what the console has; Apple GPUs offer
     * only the 32-bit float one. */
    vk.depth_fmt = VK_FORMAT_D24_UNORM_S8_UINT;
    vkGetPhysicalDeviceFormatProperties(vk.phys, vk.depth_fmt, &fp);
    if (!(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT))
        vk.depth_fmt = VK_FORMAT_D32_SFLOAT_S8_UINT;

    {
        const char *e = getenv("RECOMP_VK_FRAMES");
        s_frames = e && *e == '1' ? 1 : FRAMES;
        s_frames_block = e && *e == '0';
    }
    pci.queueFamilyIndex = vk.qfam;
    pci.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    cai.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    cai.commandBufferCount = 2;
    memset(s_fc, 0, sizeof s_fc);
    for (i = 0; i < FRAMES; i++) {
        FrameCtx *f = &s_fc[i];
        VkCommandBuffer cbs[2];
        if (vkCreateCommandPool(vk.dev, &pci, NULL, &f->pool) != VK_SUCCESS)
            return 0;
        cai.commandPool = f->pool;
        if (vkAllocateCommandBuffers(vk.dev, &cai, cbs) != VK_SUCCESS)
            return 0;
        f->cmd = cbs[0];
        f->cmd_up = cbs[1];
        if (vkCreateFence(vk.dev, &fci, NULL, &f->fence) != VK_SUCCESS
                || vkCreateSemaphore(vk.dev, &sci, NULL, &f->acquired) != VK_SUCCESS
                || vkCreateSemaphore(vk.dev, &sci, NULL, &f->rendered) != VK_SUCCESS)
            return 0;
    }

    if (!image_make(1, 1, VK_FORMAT_R8G8B8A8_UNORM,
                    VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
                    VK_IMAGE_ASPECT_COLOR_BIT, &vk.dummy, &vk.dummy_mem, &vk.dummy_view))
        return 0;
    if (!target_make_fitting())
        return 0;
    s_made_w = vk.tw; s_made_h = vk.th;

    /* Bindings as the HLSL registers map: b0-b2 at 0-2, t0-t3 at 8-11,
     * s0-s3 at 16-19 (the bases given to shaderc below). */
    memset(b, 0, sizeof b);
    for (i = 0; i < 3; i++) {
        b[i].binding = (uint32_t)i;
        b[i].descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC;
        b[i].descriptorCount = 1;
        b[i].stageFlags = i == 0 ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT;
    }
    for (i = 0; i < STAGES; i++) {
        b[3 + i].binding = 8 + (uint32_t)i;
        b[3 + i].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;
        b[3 + i].descriptorCount = 1;
        b[3 + i].stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
        b[3 + STAGES + i].binding = 16 + (uint32_t)i;
        b[3 + STAGES + i].descriptorType = VK_DESCRIPTOR_TYPE_SAMPLER;
        b[3 + STAGES + i].descriptorCount = 1;
        b[3 + STAGES + i].stageFlags = VK_SHADER_STAGE_FRAGMENT_BIT;
    }
    dlci.bindingCount = 3 + 2 * STAGES;
    dlci.pBindings = b;
    if (vkCreateDescriptorSetLayout(vk.dev, &dlci, NULL, &vk.dsl) != VK_SUCCESS)
        return 0;
    plci.setLayoutCount = 1;
    plci.pSetLayouts = &vk.dsl;
    if (vkCreatePipelineLayout(vk.dev, &plci, NULL, &vk.pl) != VK_SUCCESS)
        return 0;
    ps[0].type = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC; ps[0].descriptorCount = 3 * 8192;
    ps[1].type = VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE;          ps[1].descriptorCount = STAGES * 8192;
    ps[2].type = VK_DESCRIPTOR_TYPE_SAMPLER;                ps[2].descriptorCount = STAGES * 8192;
    dpci.maxSets = 8192;
    dpci.poolSizeCount = 3;
    dpci.pPoolSizes = ps;

    /* [frames] A set of buffers for each frame in flight; with room for one only, one frame at a time. */
    for (i = 0; i < s_frames; i++) {
        FrameCtx *f = &s_fc[i];
        if (vkCreateDescriptorPool(vk.dev, &dpci, NULL, &f->dpool) != VK_SUCCESS
                || !ring_make(&f->vtx, 48u << 20, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT)
                || !ring_make(&f->idx, 4u << 20, VK_BUFFER_USAGE_INDEX_BUFFER_BIT)
                || !ring_make(&f->ubo, 16u << 20, VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT)
                || !ring_make(&f->stage, 64u << 20, VK_BUFFER_USAGE_TRANSFER_SRC_BIT)) {
            if (i == 0)
                return 0;
            LOG("no room for a second frame's buffers: one frame at a time");
            ring_free(&f->vtx); ring_free(&f->idx); ring_free(&f->ubo); ring_free(&f->stage);
            if (f->dpool) vkDestroyDescriptorPool(vk.dev, f->dpool, NULL);
            f->dpool = VK_NULL_HANDLE;
            s_frames = 1;
        }
    }
    s_fi = s_frames - 1;                /* the first frame takes set 0 */
    LOG("%s", s_frames_block ? "every frame is waited for (RECOMP_VK_FRAMES=0)"
            : s_frames > 1 ? "two frames in flight: the next is recorded while the GPU draws"
            : "one frame's buffers: a frame is waited for when the next begins");

    /* The stand-in for an empty stage, cleared to nothing, as Direct3D samples it. */
    {
        VkClearColorValue zero;
        VkImageSubresourceRange range = { VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1 };
        VkCommandBuffer cb = once_begin();
        memset(&zero, 0, sizeof zero);
        image_layout(cb, vk.dummy, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED,
                     VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL);
        vkCmdClearColorImage(cb, vk.dummy, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &zero, 1, &range);
        image_layout(cb, vk.dummy, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
                     VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
        once_end();
    }

''')
one("static int s_gamma_tried;\nstatic int gamma_make(void)\n", "static int s_gamma_tried;\nstatic uint32_t s_made_w, s_made_h;      /* the target as it was last made */\nstatic int gamma_make(void)\n")

# ---- the device takes its size from target_size
one("""    vk.scale = s_scaling ? s_render_scale : 1;
    vk.tw = s_scaling ? d3d8_canvas_width(vk.lw, vk.lh, vk.scale, s_canvas_num, s_canvas_den)
                      : vk.lw * vk.scale;
    vk.th = vk.lh * vk.scale;
    if (!device_make() || !resources_make()) {""", """    target_size();
    if (!device_make() || !resources_make()) {""")
one("""    LOG("ready: %ux%u target (%ux%u at scale %u), depth format %s", vk.tw, vk.th, vk.lw, vk.lh,
        vk.scale, vk.depth_fmt == VK_FORMAT_D24_UNORM_S8_UINT ? "D24S8" : "D32FS8");""",
    """    LOG("ready: %ux%u target (%ux%u at scale %u), %u sample%s a pixel, depth format %s", vk.tw, vk.th, vk.lw, vk.lh,
        vk.scale, vk.samples, vk.samples == 1 ? "" : "s", vk.depth_fmt == VK_FORMAT_D24_UNORM_S8_UINT ? "D24S8" : "D32FS8");""")
p.write_text(s, encoding="utf8", newline="\n")

h = root / "src/d3d/d3d8_vk.h"; t = h.read_text(encoding="utf8")
a = "/* DXT textures kept compressed on the GPU"
assert t.count(a) == 1 and "d3d8_vk_set_target" not in t
t = t.replace(a, """/* The picture's height in lines (480, 720, 1080, 1440, 2160...; 0 = the title's own times the render scale) and its
 * samples a pixel (1, 2 or 4: multisampling). Before the device is made, or after, from the thread that draws and
 * between frames: the target is then made again. With no room on the device: fewer samples, then fewer lines. */
void d3d8_vk_set_target(unsigned lines, unsigned samples);
/* What the device made of it. */
void d3d8_vk_get_target(unsigned *width, unsigned *height, unsigned *samples);
/* Milliseconds the drawing thread waited for the GPU since the last call (two frames are in flight, so none while
 * the GPU keeps up). */
double d3d8_vk_gpu_wait_ms(void);

""" + a)
h.write_text(t, encoding="utf8", newline="\n")
print("patched")
