# [GUIDE] Honor Pad V8 (BRT-W09) — Unlock bootloader & install Magisk (no exploit, vendor-policy based)

*Tested on: Honor Pad V8 BRT-W09, MT6893 family (platform `mt8797` / Kompanio 1300T), MagicOS 6.1 / Android 12,
firmware 6.1.0.245C00. This is a research note for owners of the device. No vendor binaries are provided.*

---

## The situation

Honor stopped issuing unlock codes years ago. On BRT-W09, fastboot `flashing unlock` is rejected outright,
and even after rewriting seccfg's `lock_state`, fastboot and Android still report `USER LOCKED`.
Community guides for this tablet all stop at "seccfg doesn't work" or "Magisk-patched boot is rejected by AVB".

This guide goes one layer up: **the preloader**.

## Idea

1. **When seccfg is unlocked, the preloader skips lk authentication**
   (`[SEC_POLICY] lock_state = 0x3 → [PART] img_auth_required = 0`).
2. Hence **lk itself can be patched**: force its lock-state reader to report "unlocked",
   so lk stops enforcing AVB on modified boot images.
3. **Magisk must be injected into the `ramdisk_b` partition** — Honor's lk merges a second ramdisk
   (`[RAMDISK_M]`) that overrides `/init` from the boot image. And use **Magisk v27.0**; v31.x
   starts magiskinit but magiskd never comes up on this device.

Result: `verifiedbootstate=orange`, Magisk root surviving reboots. No memory-corruption exploit involved.

## What you need

- BROM access (Vol+ & Vol− while plugging USB, device powered off) and mtkclient;
- Full backups (all partitions, UFS boot LUNs, RPMB) with verified checksums;
- Ability to flash via BROM — **fastboot remains locked; it is not the channel**.

## lk patch (firmware 6.1.0.245C00)

lk link base: `0x4820b00c`; file offset = `0x200 + (VA − base)`.

| VA | original | patch |
|---|---|---|
| `0x4824cbb8` | `08 b5 01 f0` | `01 20 70 47` (`movs r0,#1; bx lr`) |
| `0x482b29f6` | `01 28 08 bf 20 60` | `01 20 20 60 00 bf` |

The script (`tools/lk_unlock_patch.py`) validates the original bytes and refuses to patch mismatches.
Other firmwares: re-locate offsets by finding a cluster of `androidboot.verifiedbootstate=...` strings and
solving the link base via 32-bit absolute references, then disassembling the PC-relative Thumb functions.

## Steps

1. Back up: lk_a/b, boot_a/b, ramdisk_a/b, seccfg, vbmeta_b, RPMB, boot LUNs.
2. `mtk da seccfg unlock` → verify `img_auth_required = 0` in expdb.
3. Patch lk, flash `lk_b` via BROM.
4. Patch stock `ramdisk_b.img` with Magisk v27 `boot_patch.sh` on-device, flash via BROM.
5. Boot, `su -c id` → uid 0. Optionally hide with Zygisk + Zygisk Assistant (Shamiko is gone).

## Rollback

Flash stock lk_b / ramdisk_b / boot_b back. Keep backups.

## Notes / FAQ

- fastboot still locked — by design, it's a separate policy path.
- Magisk v31.x incompatible (magiskd never starts); v27.0 works.
- KernelSU/APatch not viable on the stock kernel (no KPROBES; MODVERSIONS + MODULE_SIG_FORCE;
  KALLSYMS_ALL off; APatch patch does not boot).
- EOL device, no OTA to worry about.

## Disclaimer

For research/education on devices you own. No vendor binaries included. Do whatever at your own risk.
