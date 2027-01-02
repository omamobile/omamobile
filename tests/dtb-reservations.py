#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""tools/dtb-reservations.py on made-up trees, alone and after dodge's stage2-dtb.py,
and tools/dodge-chain pack going on after its warnings and after a failed check, but
not after a failed stage2-dtb.py. Needs dtc (DTC=path/to/dtc); no phone, no network."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

repo = Path(__file__).resolve().parent.parent
dtc = os.environ.get("DTC") or shutil.which("dtc")
if not dtc:
    print("ok - # skip: no dtc (DTC=path/to/dtc) to compile the made-up trees")
    sys.exit()
CELLS = "#address-cells = <2>; #size-cells = <2>;"
HEAD = "warning: live reservations that the stage 2 DTB leaves uncovered (end exclusive):\n"
OURS = "note: reserved only by the stage 2 DTB:\n"
KEEP = "keep@b0000000 { reg = <0 0xb0000000 0 0x100000>; no-map; };"
OLD = "fw@90000000 { reg = <0 0x90000000 0 0x100000>; no-map; };"


def reg(*pairs):
    return "reg = <" + " ".join(f"{v >> 32:#x} {v & 0xffffffff:#x}" for v in pairs) + ">;"


def node(*pairs, more="no-map;", name="x"):
    return f"{name}@{pairs[0]:x} {{ {reg(*pairs)} {more} }};"


def tree(nodes="", header="", memory="memory", top=CELLS + " ranges;", more=""):
    """Two banks: 0x80000000-0x100000000 and 0x880000000-0x8c0000000."""
    return f"""/dts-v1/;
{header}
/ {{ {CELLS}
	{memory} {{ device_type = "memory"; {reg(0x80000000, 0x80000000, 0x880000000, 0x40000000)} }};
	reserved-memory {{ {top} {nodes} }};
	{more}
}};
"""


with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    (t / "bin").mkdir()
    (t / "bin/dtc").symlink_to(Path(dtc).resolve())
    env = {**os.environ, "PATH": f"{t / 'bin'}:{os.environ['PATH']}"}

    def build(name, dts):
        subprocess.run([dtc, "-q", "-I", "dts", "-O", "dtb", "-o", t / name, "-"], input=dts, text=True, check=True)
        return t / name

    def check(live, ours):
        r = subprocess.run([sys.executable, "-I", repo / "tools/dtb-reservations.py", live, ours], capture_output=True, text=True)
        assert not r.stdout, r.stdout
        return r.returncode, r.stderr

    def case(what, live, ours, want, status=0):
        got = check(build("live.dtb", live), build("ours.dtb", ours))
        assert got == (status, want), (what, got)
        print("ok -", what)

    # #1677 on dodge, with invented addresses. Two holes between three banks.
    def dodge(nodes):
        return tree(nodes, more='memory@200000000 { device_type = "memory"; reg = <2 0 0 0x100000>; };')

    gaps = node(0x110000000, 0x4000) + node(0x120000000, 0x80000) + node(0x300000000, 0x800000)
    # qdss, trust-ui-vm and oem-vm are reusable. device_info_mem and splash are ordinary.
    addresses = [0x81000000, 0x82000000, 0x200010000, 0x200020000, 0x881000000]
    stock = "".join(node(a, 0x1000, more="reusable;" if i < 3 else "") for i, a in enumerate(addresses))
    board = "".join(node(a, 0x1000, name="board") for a in addresses)
    pools = ("  0x81000000-0x81001000  4096 bytes\n  0x82000000-0x82001000  4096 bytes\n"
             "  0x200010000-0x200011000  4096 bytes\n")
    ordinary = "  0x200020000-0x200021000  4096 bytes\n  0x881000000-0x881001000  4096 bytes\n"
    case("dodge: three omissions in holes, five stricter mappings", dodge(gaps + stock), dodge(board),
         "note: reusable in the live DTB, no-map in the stage 2 DTB (end exclusive):\n" + pools +
         "note: mapped in the live DTB, no-map in the stage 2 DTB (end exclusive):\n" + ordinary)
    case("dodge: losing no-map warns for all five", dodge(board), dodge(stock),
         "warning: no-map in the live DTB, reusable in the stage 2 DTB (end exclusive):\n" + pools +
         "warning: no-map in the live DTB, mapped in the stage 2 DTB (end exclusive):\n" + ordinary)
    case("dodge: unchanged attributes", dodge(gaps + stock), dodge(stock), "")
    case("dodge: one page crosses into the middle bank", dodge(gaps + stock + node(0x1fffff000, 0x2000)), dodge(stock),
         HEAD + "  0x200000000-0x200001000  4096 bytes\n")
    case("dodge: one in-RAM omission", dodge(gaps + stock + node(0x83000000, 0x2000)), dodge(stock),
         HEAD + "  0x83000000-0x83002000  8192 bytes\n")

    # Alone
    at = 0x90000000
    lost = HEAD + "  0x90000000-0x90003000  12288 bytes\n"
    case("the same range under another name is quiet", tree(node(at, 0x3000)), tree(node(at, 0x3000, name="y")), "")
    case("a larger range is quiet", tree(node(at, 0x3000)), tree(node(at - 0x1000, 0x9000)), "")
    case("two ranges that touch, and two that overlap, are quiet", tree(node(at, 0x3000) + node(at + 0x10000, 0x3000)),
         tree(node(at, 0x1000) + node(at + 0x1000, 0x2000) + node(at + 0x10000, 0x2000) + node(at + 0x11000, 0x2000)), "")
    case("a gap in the middle is named to the byte", tree(node(at, 0x3000)), tree(node(at, 0x1000) + node(at + 0x1001, 0x1fff)),
         HEAD + "  0x90001000-0x90001001  1 bytes\n")
    case("lost ranges that touch or lie inside each other are one", tree(node(at, 0x2000) + node(at + 0x800, 0x1000) + node(at + 0x2000, 0x1000)), tree(), lost)
    case("neighbours on both sides cover nothing", tree(node(at, 0x3000)), tree(node(at - 0x1000, 0x1000) + node(at + 0x3000, 0x1000)),
         lost + OURS + "  0x8ffff000-0x90000000  4096 bytes\n  0x90003000-0x90004000  4096 bytes\n")
    case("only the part inside RAM counts, across 4 GiB and at a bank above it",
         tree(node(0xfffff000, 0x2000) + node(0x87ffff000, 0x2000)), tree(),
         HEAD + "  0xfffff000-0x100000000  4096 bytes\n  0x880000000-0x880001000  4096 bytes\n")
    case("a header entry counts on either side", tree(header="/memreserve/ 0x90000000 0x3000;"), tree(), lost)
    case("a header entry covers a mapped node", tree(node(at, 0x3000, more="")), tree(header="/memreserve/ 0x90000000 0x3000;"), "")
    case("every range of a live reg counts, but only the first of ours",
         tree(node(at, 0x1000, at + 0x4000, 0x1000)), tree(node(at, 0x1000, at + 0x4000, 0x1000)),
         HEAD + "  0x90004000-0x90005000  4096 bytes\n")
    case("disabled nodes reserve nothing", tree(node(at + 0x10000, 0x1000, more='status = "disabled";') + node(at, 0x3000)),
         tree(node(at, 0x3000, more='status = "disabled"; no-map;')), lost)
    case("another mapping is a warning of its own", tree(node(at, 0x3000)), tree(node(at, 0x3000, more="reusable;")),
         "warning: no-map in the live DTB, reusable in the stage 2 DTB (end exclusive):\n  0x90000000-0x90003000  12288 bytes\n")
    both, plain, kept, pool = "/memreserve/ 0x90000000 0x3000;", node(at, 0x3000, more=""), node(at, 0x3000), node(at, 0x3000, more="reusable;")
    differ = "{}: {} in the live DTB, {} in the stage 2 DTB (end exclusive):\n  0x90000000-0x90003000  12288 bytes\n"
    for name, headers in (("live", (both, "")), ("stage 2", ("", both)), ("either", (both, both))):
        for nodes, said in (((kept, kept), ""), ((pool, pool), ""), ((kept, plain), differ.format("warning", "no-map", "mapped")), ((plain, kept), differ.format("note", "mapped", "no-map")),
                            ((pool, plain), differ.format("note: reuse policy", "reusable", "mapped")), ((plain, pool), differ.format("note: reuse policy", "mapped", "reusable")), ((kept, pool), differ.format("warning", "no-map", "reusable"))):
            got = check(*(build(f, tree(n, h)) for f, n, h in zip(("live.dtb", "ours.dtb"), nodes, headers)))
            assert got == (0, said), (name, nodes, got)
        print("ok - a header entry on the same bytes in", name, "tree neither hides a node's mapping nor adds one")
    case("a header entry alone is mapped, and only the bytes that differ are named", tree(header=both), tree(node(at + 0x1000, 0x1000), both),
         "note: mapped in the live DTB, no-map in the stage 2 DTB (end exclusive):\n  0x90001000-0x90002000  4096 bytes\n")
    case("nodes that disagree are not guessed at, and the rest still compared", tree(kept + node(at + 0x2000, 0x2000, more="")), tree(plain),
         HEAD + "  0x90003000-0x90004000  4096 bytes\n" + differ.format("warning", "no-map", "mapped").replace("3000  12288", "2000  8192")
         + "warning: live reservation not compared: nodes disagree on the mapping of 0x90002000-0x90003000, and Linux may refuse all of one\n", 1)
    case("dynamic ones are counted, not compared, and cover nothing", tree("pool { size = <0 0x1000>; };" + node(at, 0x3000)), tree("pool { size = <0 0x3000>; };"),
         lost + "note: 1 live reservation(s) without a fixed address not compared\n")
    case("a node it can't read is named, and the rest still compared", tree(f"odd {{ reg = <1 2 3>; }}; {node(at, 0x3000)}"), tree(),
         lost + "warning: live reservation not compared: 'odd': reg doesn't fit #address-cells and #size-cells\n", 1)
    case("no-map with reusable is not guessed at", tree(node(at, 0x3000)), tree(node(at, 0x3000, more="no-map; reusable;")),
         lost + "warning: stage 2 reservation not compared: 'x@90000000': both no-map and reusable\n", 1)
    case("a /reserved-memory that Linux ignores is not cover", tree(node(at, 0x3000)), tree(node(at, 0x3000), top=CELLS),
         "reservations not compared: stage 2 DTB: /reserved-memory needs the root's cells and a ranges property, or Linux ignores it\n", 1)
    case("nor is one that translates addresses", tree(node(at, 0x3000), top=CELLS + " ranges = <0 0x90000000 0 0xa0000000 0 0x3000>;"), tree(node(at, 0x3000)),
         "reservations not compared: live DTB: /reserved-memory translates addresses (ranges isn't empty), which isn't supported\n", 1)
    case("no RAM, nothing to compare", tree(node(at, 0x3000)).replace('device_type = "memory";', ""), tree(), "reservations not compared: live DTB: no RAM\n", 1)
    one = ("/dts-v1/; / { #address-cells = <1>; #size-cells = <1>; memory@0 { device_type = \"memory\"; reg = <0 0x10000>; };"
           " reserved-memory { #address-cells = <1>; #size-cells = <1>; ranges; %s }; };")
    case("one address cell and one size cell", one % "a@1000 { reg = <0x1000 0x1000>; };", one % "", HEAD + "  0x1000-0x2000  4096 bytes\n")

    good = build("good.dtb", tree(KEEP)).read_bytes()
    whole = "not a complete flattened device tree\n"
    for what, data, why in (("empty", b"", whole), ("not a tree", b"x" * 100, whole), ("cut off", good[:-9], whole),
                            ("cut off, with its size corrected", good[:4] + (len(good) - 60).to_bytes(4, "big") + good[8:-60], "\n")):
        (t / "bad.dtb").write_bytes(data)
        for pair in ((t / "bad.dtb", t / "good.dtb"), (t / "good.dtb", t / "bad.dtb")):
            status, said = check(*pair)
            assert status == 1 and said.startswith("reservations not compared: ") and said.endswith(why) and said.count("\n") == 1, (what, said)
    print("ok - a damaged tree on either side is one line and exit 1")

    # After stage2-dtb.py: fw moved, one added above 4 GiB, one in the header
    board = tree(KEEP + OLD, memory="memory@80000000", more=f"""chosen {{ {CELLS} ranges; }};
	soc@0 {{ {CELLS} display-subsystem@ae00000 {{ compatible = "qcom,sm8750-mdss"; {reg(0xae00000, 0x1000)} }}; }};""")
    moved = tree(KEEP + node(0x91000000, 0x100000) + node(0x890000000, 0x200000), "/memreserve/ 0xa1000000 0x10000;")
    want = HEAD + "  0x91000000-0x91100000  1048576 bytes\n  0xa1000000-0xa1010000  65536 bytes\n  0x890000000-0x890200000  2097152 bytes\n" \
        + OURS + "  0x90000000-0x90100000  1048576 bytes\n"
    script = repo / "device/dodge/chainload/stage2-dtb.py"
    build("board.dtb", board)
    for options, splash in (([], ""), (["splash", "fb"], "  0xfc800000-0xff300000  45088768 bytes\n")):
        for live, said in ((moved, want + splash), (tree(KEEP + OLD), "")):
            files = build("live.dtb", live), t / "stage2.dtb"
            inputs = t / "board.dtb", files[0]
            original = [f.read_bytes() for f in inputs]
            subprocess.run([sys.executable, "-I", script, *inputs, files[1], *options], env=env, check=True)
            assert original == [f.read_bytes() for f in inputs]
            before = [f.read_bytes() for f in files]
            assert check(*files) == (0, said), check(*files)
            assert before == [f.read_bytes() for f in files]
        print("ok - after stage2-dtb.py", *options, "it names what was lost, is quiet when nothing was, and changes neither tree")

    # tools/dodge-chain pack, stopped at its next step by a cached download that fails its checksum
    r = t / "repo"
    for d in ("tools", "chainload", "kernel/scripts", "out/arch/arm64/boot", "dl", "src/system/tools/mkbootimg"):
        (r / d).mkdir(parents=True)
    shutil.copy(repo / "tools/dodge-chain", r / "tools")
    for f in ("chainload/init", "kernel/scripts/config", "out/arch/arm64/boot/Image", "out/.config", "initrd", "src/system/tools/mkbootimg/mkbootimg.py"):
        (r / f).touch()
    (r / "kernel/scripts/config").chmod(0o755)
    version = next(x for x in (r / "tools/dodge-chain").read_text().splitlines() if x.startswith("ALPINE_VER=")).split("=")[1]
    (r / f"dl/alpine-minirootfs-{version}-aarch64.tar.gz").touch()
    env |= dict(CHAINLOAD_DIR=f"{r}/chainload", KERNEL_DIR=f"{r}/kernel", STAGE2_OUT=f"{r}/out", CHAIN_OUT=f"{r}/chain", STAGE2_DTB_IN=f"{t}/board.dtb",
                STAGE2_INITRD=f"{r}/initrd", LIVE_DTB=f"{t}/live.dtb", ALPINE_DL=f"{r}/dl", SRC_DIR=f"{r}/src", JOBS="1", DTB_OPTS="splash fb")
    env.pop("STAGE2_IMAGE", None)
    build("live.dtb", moved)
    real = (repo / "tools/dtb-reservations.py").read_text()
    incomplete = "warning: the reservation check is incomplete; packing goes on"
    for what, checker, stage2, expected, absent, status in (
            ("goes on after its warnings", real, script.read_text(), [want, "checksum mismatch for the cached"], [incomplete], 1),
            ("goes on after a check that crashes", "raise RuntimeError('made up')", script.read_text(), [incomplete, "checksum mismatch for the cached"], [], 1),
            ("still stops at a failed stage2-dtb.py", real, "raise SystemExit(37)", [], ["Live reservations", incomplete, "checksum mismatch"], 37)):
        (r / "tools/dtb-reservations.py").write_text(checker)
        (r / "chainload/stage2-dtb.py").write_text(stage2)
        shutil.rmtree(r / "chain", ignore_errors=True)
        (r / "chain").mkdir()
        p = subprocess.run(["bash", r / "tools/dodge-chain", "pack"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert p.returncode == status and all(x in p.stdout for x in expected) and not any(x in p.stdout for x in absent), (what, p.stdout)
        print("ok - tools/dodge-chain pack", what)
