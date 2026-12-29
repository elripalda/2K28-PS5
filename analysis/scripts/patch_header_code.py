"""Toolkit patch (tools/recomp/config.py): code in the executable's header page can be translated.
An XBE's header takes the first page of the image (0x00010000 to 0x00011000 for every retail title) and is mostly
empty behind the section table. SOFTDRINK keeps three pieces of code there (0x00010A10, called in every game;
0x00010B40; 0x00010CAC). The lifter looked addresses up in the sections only, found no bytes for these and wrote empty
functions ("translation failed"). The header's page now maps to the start of the file, and counts as code.
Usage: patch_header_code.py <toolkit>"""
import sys, pathlib
p = pathlib.Path(sys.argv[1]) / "tools/recomp/config.py"; b = p.read_bytes(); crlf = b"\r\n" in b
s = b.decode("utf8").replace("\r\n", "\n")


def one(a, c):
    global s
    assert s.count(a) == 1, (s.count(a), a[:70])
    s = s.replace(a, c)


one("""            if va - s.va >= s.raw_size:
                return None
            return offset
    return None
""", """            if va - s.va >= s.raw_size:
                return None
            return offset
    if HEADER_VA <= va < HEADER_VA + HEADER_SIZE:      # [header code] the header's page is the start of the file
        return va - HEADER_VA
    return None
""")
one("""def va_to_file_offset(va):
    \"\"\"Convert virtual address to XBE file offset.\"\"\"
""", """# [header code] Where every retail XBE's header is loaded, and how much of the image it takes.
HEADER_VA = 0x00010000
HEADER_SIZE = 0x1000


def va_to_file_offset(va):
    \"\"\"Convert virtual address to XBE file offset.\"\"\"
""")
one("""    for s in _SECTIONS:
        if s.va <= va < s.va + s.va_size:
            return s.is_code
    return False
""", """    for s in _SECTIONS:
        if s.va <= va < s.va + s.va_size:
            return s.is_code
    return HEADER_VA <= va < HEADER_VA + HEADER_SIZE   # [header code] a mod may keep code in its spare room
""")
p.write_bytes((s.replace("\n", "\r\n") if crlf else s).encode("utf8"))
# and the test beside it
t = pathlib.Path(sys.argv[1]) / "tools/recomp/test_config.py"; tb = t.read_bytes(); tcrlf = b"\r\n" in tb
s = tb.decode("utf8").replace("\r\n", "\n")
one("""    assert config.va_to_file_offset(0x7FFFFFFF) is None
""", """    assert config.va_to_file_offset(0x7FFFFFFF) is None
    assert config.va_to_file_offset(0x00010A10) == 0xA10       # [header code] the header's page is the start of the file
    assert config.is_code_address(0x00010A10) and not config.is_code_address(0x0000FFFF)
""")
t.write_bytes((s.replace("\n", "\r\n") if tcrlf else s).encode("utf8"))
print("patched")
