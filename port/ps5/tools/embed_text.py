#!/usr/bin/env python3
"""Text files as C strings, for sources a program hands to a compiler at run time.

    python embed_text.py OUT.c NAME=FILE [NAME=FILE ...]

Writes `const char NAME[]` for each file (its bytes and a closing 0). Used for AMD's FSR 1 headers, which the PS5 port
puts in front of its upscaling shaders: third_party/fsr1/fsr1_text.c is this script's output, kept in the tree so that
no build step needs Python."""
import sys
out = ["/* Made by tools/embed_text.py; do not edit. The text is the files named, byte for byte. */\n"]
for arg in sys.argv[2:]:
    name, path = arg.split("=", 1)
    data = open(path, "rb").read().replace(b"\r\n", b"\n")
    out.append("/* %s, %d bytes */\nconst char %s[] = {\n" % (path.replace("\\", "/").split("/")[-1], len(data), name))
    for i in range(0, len(data), 24):
        out.append(",".join(str(b) for b in data[i:i + 24]) + ",\n")
    out.append("0 };\n")
open(sys.argv[1], "w", newline="\n").write("".join(out))
