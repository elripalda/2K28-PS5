#!/bin/bash
# In Ubuntu: the build tools (cmake, ninja, meson, ...) unpacked into ~/ps5/host, nothing installed system-wide and no
# administrator rights: the packages an install would fetch are downloaded and extracted. Afterwards: . ~/ps5/host/env.sh
set -e
H=~/ps5/host; mkdir -p $H/debs $H/root; cd $H/debs
P="meson ninja-build cmake flex bison glslang-tools pkg-config gcc g++ python3-mako python3-ply python3-yaml python3-pil"
# a package list of our own: the system's may be stale and only an administrator can refresh it
mkdir -p $H/lists/partial $H/cache/archives/partial; O="-o Dir::State::lists=$H/lists -o Dir::Cache=$H/cache -o Debug::NoLocking=1"
apt-get $O update > update.log 2>&1 || { tail -4 update.log; exit 1; }
L=$(apt-get $O -s install --no-install-recommends $P | awk '/^Inst /{print $2}'); echo "$(echo "$L" | wc -l) packages"
apt-get $O download $L > get.log 2>&1 || { tail -5 get.log; exit 1; }
for d in *.deb; do dpkg -x "$d" $H/root; done
# Mesa wants meson 1.4 or later, which Ubuntu 24.04 does not have: a later release's package (python only)
A=http://archive.ubuntu.com/ubuntu
f=$(wget -qO- $A/dists/resolute/universe/binary-amd64/Packages.xz | xz -d | awk '/^Package: meson$/{p=1} p&&/^Filename:/{print $2; exit}')
wget -q $A/$f -O meson-new.deb; rm -rf $H/root/usr/lib/python3/dist-packages/mesonbuild $H/root/usr/bin/meson; dpkg -x meson-new.deb $H/root
cat > $H/env.sh <<X
R=$H/root
export PATH=\$R/usr/bin:\$PATH LD_LIBRARY_PATH=\$R/usr/lib/x86_64-linux-gnu:\$R/lib/x86_64-linux-gnu PYTHONPATH=\$R/usr/lib/python3/dist-packages
export BISON_PKGDATADIR=\$R/usr/share/bison M4=\$R/usr/bin/m4
X
. $H/env.sh
for t in cmake ninja meson flex bison m4 glslangValidator pkg-config gcc g++; do printf "%s: %s\n" $t "$($t --version 2>&1 | head -1)"; done
python3 -c 'import mako, ply, yaml, PIL; print("python modules ok")'
printf '#include <stdio.h>\n#include <vector>\nint main(){std::vector<int> v(3); printf("host c++ ok %%zu\\n", v.size());}' > t.cc; for c in g++ clang++-18; do $c t.cc -o t 2>&1 | head -3 && ./t; done
