#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Warn about memory that a live device tree reserves and a stage 2 one doesn't.

Usage: dtb-reservations.py <live.dtb> <stage2.dtb>
Compares bytes, not node names: /reserved-memory and /memreserve/ entries,
inside the live tree's RAM. Prints nothing when every live range is reserved
the same way; node names appear only for a node it can't read. Changes neither
file. Exits 0 after a full comparison, with or without warnings, and 1 when
part of it couldn't be done.

Losing no-map exposes bytes to the linear map. Adding it is informational.
Both ordinary and reusable reservations allow mapping. Adding reusable
permits temporary use and removing it withdraws that permission. Report
either policy change without inferring a change in mapping.
"""
import struct, sys

KINDS = ("no-map", "reusable", "mapped")  # mapped: reserved, and still in the kernel's linear map


def text(block, start):
    """The name at start, and where it ends."""
    end = block.find(b"\0", start)
    if end < 0:
        raise ValueError("a name runs past the end of its block")
    return block[start:end].decode("ascii"), end


def parse(path):
    """The /memreserve/ ranges and the root node; a node is (properties, children)."""
    with open(path, "rb") as f:
        data = f.read()
    magic, total, tree, strings, rsv, version, compatible, _, names_size, tree_size = struct.unpack_from(">10I", data.ljust(40, b"\0"))
    if magic != 0xD00DFEED or version < 16 or not version >= compatible <= 17 or total > len(data):
        raise ValueError("not a complete flattened device tree")
    if version == 16:
        tree_size = total - tree  # the field is new in version 17
    if min(tree, strings, rsv) < 36 or max(tree + tree_size, strings + names_size, rsv + 16) > total or tree % 4 or rsv % 8:
        raise ValueError("its header places a block outside the file, or unaligned")
    entries = data[:min(x for x in (tree, strings, total) if x > rsv)]
    names, tree = data[strings:strings + names_size], data[tree:tree + tree_size]
    header, stack, roots, pos = [], [], {}, 0
    while True:
        start, size = struct.unpack_from(">QQ", entries, rsv)
        if not size:
            break
        header.append((start, start + size))
        rsv += 16
    if start or any(end > 1 << 64 for _, end in header):
        raise ValueError("a /memreserve/ entry is empty or passes the end of the address space")
    while True:
        tag, = struct.unpack_from(">I", tree, pos)
        pos += 4
        if tag == 1:  # a node begins
            (name, end), node = text(tree, pos), ({}, {})
            siblings = stack[-1][1] if stack else roots
            if name in siblings:
                raise ValueError(f"two nodes called {name!r}")
            siblings[name] = node
            stack.append(node)
            pos = end + 4 & ~3
        elif tag == 2:  # it ends
            stack.pop()
        elif tag == 3:  # a property
            size, at = struct.unpack_from(">II", tree, pos)
            end, name = pos + 8 + size, text(names, at)[0]
            props, children = stack[-1]
            if name in props or children:
                raise ValueError(f"property {name!r} is there twice, or after a subnode")
            props[name] = tree[pos + 8:end]
            pos = end + 3 & ~3
        elif tag == 9 and "" in roots and not stack:
            return header, roots[""]
        elif tag != 4:  # 4 is padding
            raise ValueError("damaged structure block")


def cells(props):
    value = [props.get(k) for k in ("#address-cells", "#size-cells")]
    if any(v not in (b"\0\0\0\1", b"\0\0\0\2") for v in value):
        raise ValueError("#address-cells and #size-cells must be 1 or 2")
    return [v[3] for v in value]


def ranges(reg, address, size):
    step = 4 * (address + size)
    if not reg or len(reg) % step:
        raise ValueError("reg doesn't fit #address-cells and #size-cells")
    out = []
    for i in range(0, len(reg), step):
        start = int.from_bytes(reg[i:i + 4 * address], "big")
        out.append((start, start + int.from_bytes(reg[i + 4 * address:i + step], "big")))
        if out[-1][1] > 1 << 64:
            raise ValueError("a range passes the end of the address space")
    return out


def enabled(props):
    return props.get("status", b"okay\0") in (b"okay\0", b"ok\0")


def read(path, first_only=False):
    """RAM, all fixed reservations, the same by kind, how many are dynamic, and what couldn't be compared."""
    header, (props, nodes) = parse(path)
    width, ram, dynamic, problems = cells(props), [], 0, []
    kinds = {k: [] for k in KINDS}
    for p, _ in nodes.values():
        if p.get("device_type") == b"memory\0" and enabled(p):
            if "linux,usable-memory" in p:
                raise ValueError("linux,usable-memory isn't supported")
            ram += ranges(p.get("reg"), *width)
    tops = [n for name, n in nodes.items() if name.split("@")[0] == "reserved-memory"]
    if len(tops) > 1:
        raise ValueError("more than one /reserved-memory")
    props, nodes = tops[0] if tops else ({}, {})
    if nodes and (cells(props) != width or "ranges" not in props):
        raise ValueError("/reserved-memory needs the root's cells and a ranges property, or Linux ignores it")
    if props.get("ranges"):
        raise ValueError("/reserved-memory translates addresses (ranges isn't empty), which isn't supported")
    for name, (p, _) in nodes.items():
        if not enabled(p):
            continue
        try:
            if not p.get("reg") and "size" in p:
                dynamic += 1
                continue
            if "no-map" in p and "reusable" in p:
                raise ValueError("both no-map and reusable")
            found = ranges(p.get("reg"), *width)
            kind = "no-map" if "no-map" in p else "reusable" if "reusable" in p else "mapped"
            # Linux 7.3 reserves only the first range of a node (of_reserved_mem.c)
            kinds[kind] += found[:1] if first_only else found
        except ValueError as e:
            problems.append(f"{name!r}: {e}")
    # Linux refuses a whole no-map node that overlaps one it already reserved, so
    # the order of the nodes counts there (of_reserved_mem.c): no kind is taken
    unclear = both(kinds["no-map"], kinds["reusable"]) + both(kinds["mapped"], kinds["no-map"] + kinds["reusable"])
    problems += [f"nodes disagree on the mapping of {a:#x}-{b:#x}, and Linux may refuse all of one" for a, b in both(unclear, ram)]
    fixed = header + sum(kinds.values(), [])
    # A header entry only says reserved, and Linux adds it after the nodes: they decide the mapping
    kinds["mapped"] = minus(kinds["mapped"] + header, kinds["no-map"] + kinds["reusable"])
    return ram, fixed, {k: minus(v, unclear) for k, v in kinds.items()}, dynamic, problems


def minus(x, y):
    """The parts of x outside y, sorted and merged. Ranges are half-open."""
    out = []
    for start, end in sorted(x):
        if start == end:
            continue
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(end, out[-1][1]))
        else:
            out.append((start, end))
    for low, high in y:
        if low < high:
            parts = [p for start, end in out for p in ((start, min(end, low)), (max(start, high), end))]
            out = [p for p in parts if p[0] < p[1]]
    return out


def both(x, y):
    return minus(x, minus(x, y))


def show(title, found):
    if found:
        print(title, *(f"  {a:#x}-{b:#x}  {b - a} bytes" for a, b in found), sep="\n", file=sys.stderr)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    trees = []
    for what, path in (("live", sys.argv[1]), ("stage 2", sys.argv[2])):
        try:
            trees.append(read(path, first_only=what != "live"))
            if what == "live" and not minus(trees[0][0], []):
                raise ValueError("no RAM")
        except (OSError, ValueError) as e:
            sys.exit(f"reservations not compared: {what} DTB: {getattr(e, 'strerror', None) or e}")
        except (IndexError, struct.error):
            sys.exit(f"reservations not compared: {what} DTB: a block is cut off or damaged")
    (ram, need, live, dynamic, problems), (_, have, ours, _, more) = trees
    need = both(need, ram)
    lost = minus(need, have)
    show("warning: live reservations that the stage 2 DTB leaves uncovered (end exclusive):", lost)
    if lost:  # without a loss these are the board's own business, such as the splash buffer
        show("note: reserved only by the stage 2 DTB:", minus(both(have, ram), need))
    for k in KINDS:
        for other in KINDS:
            if other != k:
                if k == "no-map":
                    level = "warning"
                elif other == "no-map":
                    level = "note"
                else:
                    level = "note: reuse policy"
                show(f"{level}: {k} in the live DTB, {other} in the stage 2 DTB (end exclusive):", both(both(live[k], ram), ours[other]))
    if dynamic:
        print(f"note: {dynamic} live reservation(s) without a fixed address not compared", file=sys.stderr)
    for what, found in (("live", problems), ("stage 2", more)):
        for p in found:
            print(f"warning: {what} reservation not compared: {p}", file=sys.stderr)
    return 1 if problems or more else 0


if __name__ == "__main__":
    sys.exit(main())
