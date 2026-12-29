"""Toolkit patch (d3d8_vk.c): RECOMP_WINDOW_SHOT can save a series, and without an overlay too.
It wrote what the window shows once, and only on a frame an overlay drew. For checking a launcher and the composed
picture where nobody can look: RECOMP_WINDOW_SHOT_EVERY=N saves every Nth picture the window is given, as
<file>-0001.bmp, -0002.bmp...; the single picture is as before.
Apply after patch_vk_frames_target.py. Usage: patch_vk_window_shots.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "src/d3d/d3d8_vk.c"; s = p.read_text(encoding="utf8")
def one(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a[:80]); s = s.replace(a, b)
one("static unsigned s_shot_frames;\n", "static unsigned s_shot_frames, s_shot_every, s_shot_no;\n")
one("""        if (getenv("RECOMP_WINDOW_SHOT_FRAME") && atoi(getenv("RECOMP_WINDOW_SHOT_FRAME")) > 0)
            after = atoi(getenv("RECOMP_WINDOW_SHOT_FRAME"));
    }
    if (!path || s_shot_done || (int)++s_shot_frames < after)
        return 0;
""", """        if (getenv("RECOMP_WINDOW_SHOT_FRAME") && atoi(getenv("RECOMP_WINDOW_SHOT_FRAME")) > 0)
            after = atoi(getenv("RECOMP_WINDOW_SHOT_FRAME"));
        if (getenv("RECOMP_WINDOW_SHOT_EVERY") && atoi(getenv("RECOMP_WINDOW_SHOT_EVERY")) > 0)
            s_shot_every = (unsigned)atoi(getenv("RECOMP_WINDOW_SHOT_EVERY"));
    }
    if (!path || s_shot_done)
        return 0;
    ++s_shot_frames;
    if (s_shot_every ? s_shot_frames % s_shot_every != 0 : (int)s_shot_frames < after)
        return 0;
""")
one("""    const char *path = getenv("RECOMP_WINDOW_SHOT");
    uint32_t w = vk.swap_ext.width, h = vk.swap_ext.height, x, y;""", """    const char *path = getenv("RECOMP_WINDOW_SHOT");
    char numbered[600];
    uint32_t w = vk.swap_ext.width, h = vk.swap_ext.height, x, y;""")
one("""    s_shot_pending = 0;
    s_shot_done = 1;
    f = path ? fopen(path, "wb") : NULL;""", """    s_shot_pending = 0;
    s_shot_done = !s_shot_every;
    if (path && s_shot_every) {
        snprintf(numbered, sizeof numbered, "%s-%04u.bmp", path, ++s_shot_no);
        path = numbered;
    }
    f = path ? fopen(path, "wb") : NULL;""")
one("""    LOG("window picture written to %s (%ux%u)", path, w, h);""", """    if (!s_shot_every || s_shot_no <= 2)
        LOG("window picture written to %s (%ux%u)", path, w, h);""")
one("""    if (overlay_draw(image))
        return shot_record(image);
    image_layout(vk.cmd, vk.swap_img[image], VK_IMAGE_ASPECT_COLOR_BIT,
                 VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR);
    return 0;
""", """    if (!overlay_draw(image))
        image_layout(vk.cmd, vk.swap_img[image], VK_IMAGE_ASPECT_COLOR_BIT,
                     VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR);
    return shot_record(image);
""")
p.write_text(s, encoding="utf8", newline="\n")
print("patched")
