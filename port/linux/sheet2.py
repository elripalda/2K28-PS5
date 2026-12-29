"""sheet2.py OUT.png COLUMNS FILE... -- the given pictures on one sheet, in order, each 16:9."""
import sys
from PIL import Image
f = sys.argv[3:]; c = int(sys.argv[2]); w = 1920 // c; h = w * 9 // 16
s = Image.new("RGB", (c * w, -(-len(f) // c) * h))
for i, x in enumerate(f): s.paste(Image.open(x).convert("RGB").resize((w, h), Image.LANCZOS), (i % c * w, i // c * h))
s.save(sys.argv[1]); print(len(f), "pictures")
