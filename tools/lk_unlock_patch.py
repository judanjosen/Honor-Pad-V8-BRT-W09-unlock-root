#!/usr/bin/env python3
"""BRT-W09 (Honor Pad V8, MagicOS 6.1.0.245C00) lk AVB-unlock patcher.

Applies two minimal code patches to a *stock* lk_a / lk_b image so that lk
treats the device as unlocked for verified boot and no longer halts on
modified boot images.

IMPORTANT
---------
* Only effective when the preloader already skips lk authentication, which
  happens once seccfg has been unlocked (mtkclient: `da seccfg unlock`,
  preloader log then shows `img_auth_required = 0`).
* The patch offsets are specific to this firmware (lk md5 below). Use
  --check first; if the expected bytes are not found the script refuses
  to write anything.
* Never flash without a full backup. Flash via BROM + mtkclient.

Usage:
    python lk_unlock_patch.py --in lk_b.img --check
    python lk_unlock_patch.py --in lk_b.img --out lk_b_unlock.img
"""
import argparse
import hashlib
import sys

# lk link base for firmware 6.1.0.245C00 (runtime address 0x49000000 via ATF)
LK_BASE = 0x4820B00C

# file offset = 0x200 (MKIMG header of the "lk" part) + (VA - LK_BASE)
PATCHES = [
    (
        0x4824CBB8,
        "08b501f0",
        "01207047",
        "lock-state reader -> `movs r0,#1; bx lr` (always 'unlocked')",
    ),
    (
        0x482B29F6,
        "012808bf2060",
        "0120206000bf",
        "AVB log stub -> force [out] = 1",
    ),
]

KNOWN_MD5 = {
    "77b1ffc5c4887e8fdd236ac8d68aa3df": "stock lk_a/lk_b, MagicOS 6.1.0.245C00",
}


def foff(va: int) -> int:
    return 0x200 + (va - LK_BASE)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst")
    ap.add_argument("--check", action="store_true", help="verify patch sites only")
    args = ap.parse_args()

    data = bytearray(open(args.src, "rb").read())
    md5 = hashlib.md5(data).hexdigest()
    print(f"input: {args.src}  size={len(data)}  md5={md5}")
    if md5 in KNOWN_MD5:
        print(f"known image: {KNOWN_MD5[md5]}")
    else:
        print("WARNING: md5 not in known list; offsets may not apply. Continue only if you know what you're doing.")

    ok = True
    for va, old_hex, new_hex, desc in PATCHES:
        off = foff(va)
        old = bytes.fromhex(old_hex)
        cur = bytes(data[off:off + len(old)])
        match = cur == old
        print(f"  VA 0x{va:08x} (file 0x{off:06x}) expect {old_hex} : {'OK' if match else 'MISMATCH -> ' + cur.hex()}")
        print(f"      {desc}")
        ok &= match
        if match and not args.check:
            data[off:off + len(old)] = bytes.fromhex(new_hex)

    if args.check:
        return 0 if ok else 1
    if not ok:
        print("abort: refusing to patch, byte mismatch")
        return 1
    if not args.dst:
        print("need --out")
        return 1
    open(args.dst, "wb").write(data)
    print(f"written: {args.dst}  md5={hashlib.md5(data).hexdigest()}")
    print("flash via BROM (mtkclient script: `w lk_b <file>`) and keep the stock image for rollback.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
