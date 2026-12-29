"""sheet.py OUT.png N FILE... -- N pictures spread over the given ones, on one sheet."""
import sys
from PIL import Image
f = sorted(sys.argv[3:]); n = min(int(sys.argv[2]), len(f)); f = [f[round(i*(len(f)-1)/max(1, n-1))] for i in range(n)]
c = 1 if n == 1 else 2 if n < 5 else 3 if n < 13 else 4; w = 1680//c; h = w*9//16; s = Image.new("RGB", (c*w, -(-n//c)*h))
for i, x in enumerate(f): s.paste(Image.open(x).convert("RGB").resize((w, h)), (i % c*w, i//c*h))
s.save(sys.argv[1]); print(*[x.replace("\\", "/").split("/")[-1] for x in f])
