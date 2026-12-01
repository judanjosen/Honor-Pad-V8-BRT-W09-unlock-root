# Honor Pad V8 (BRT-W09) — Bootloader Unlock + Magisk Root

> ⚠️ **DISCLAIMER**: For research on devices **you own** only. No vendor binaries are included. Modifying the boot chain risks bricking and voids warranty — you accept all consequences. Do not use on unauthorized devices or for paid services; follow local law. Full text: [DISCLAIMER.md](DISCLAIMER.md).
>
> **Target**: Honor Pad V8 (BRT-W09), MediaTek MT6893 family (platform code `mt8797`, Kompanio 1300T),
> MagicOS 6.1 / Android 12, firmware **6.1.0.245C00** (preloader built 2025-09-16, security patch 2025-03).
> Other models/firmwares: the concept applies, but **lk offsets must be re-located for your image**.
>
> This repository contains **methods and scripts only — no vendor binaries**. Dump your own images.

[中文说明 (Chinese)](README.md)

---

## TL;DR

Honor permanently closed bootloader unlocking and fastboot reports `LOCKED` regardless of seccfg.
This method reaches the same goal **without touching fastboot and without exploiting memory corruption**:

1. **The preloader skips lk authentication when seccfg is unlocked**
   (MTK `SEC_POLICY`: `lock_state = 0x3 → img_auth_required = 0`).
2. Because of that, **lk can be patched**: its "lock state reader" is forced to report *unlocked*,
   so lk stops enforcing AVB on modified boot images.
3. The **Magisk injection point is the separate `ramdisk_b` partition** — Honor's lk merges a second
   ramdisk (`[RAMDISK_M]`) which overrides `/init` from the boot image. Patch `ramdisk_b`, not `boot`.
   Use **Magisk v27.0** (v31.x: magiskinit runs but magiskd never starts on this device).

Result: `androidboot.verifiedbootstate=orange`, `flash.locked=0`, persistent Magisk root.

> fastboot **remains locked** (queries and flash commands are rejected). Everything is flashed through
> **BROM + mtkclient**.

---

## Prerequisites

- BROM access (hold Vol+ and Vol- while plugging USB on a powered-off device) and
  [mtkclient](https://github.com/bkerler/mtkclient);
- Full partition backup (GPT partitions + UFS boot LUNs + RPMB) with verified md5;
- Acceptance of risk: brick is recoverable from BROM, but only with backups.

---

## How it works

### 1. Preloader policy

After writing `lock_state = 3` (LKS_UNLOCK) into seccfg via BROM (`da seccfg unlock`), the preloader log shows:

```
[SEC_POLICY] lock_state = 0x3
[PART] img_auth_required = 0
```

lk (and other images) are then loaded **without certificate verification**.
Control experiment: modifying a single byte in lk (certificates untouched) also boots — it is a skip, not a parser bypass.

Note: fastboot still ignores seccfg (that is the official "fake unlock"), but the **preloader honors it**.

### 2. lk AVB patch

lk contains libavb. With a modified boot image it logs:

```
avb_slot_verify.c : ERROR: boot_b : Hash of data does not match digest in descriptor
avb verify failed: 3
[AVB20] lock_state = 0x0
```

and stops at a red "failed verification" screen.

lk link base (this firmware): **0x4820b00c** (PIC-style, relocated to 0x49000000 by ATF at boot).
Patch (file offset = `0x200 + (VA - base)`, 0x200 = MKIMG header):

| VA | original | patched | meaning |
|---|---|---|---|
| `0x4824cbb8` | `08 b5 01 f0` | `01 20 70 47` | `movs r0,#1; bx lr` — lock-state reader always "unlocked" |
| `0x482b29f6` | `01 28 08 bf 20 60` | `01 20 20 60 00 bf` | force `[out] = 1` in the `[AVB20]` stub |

### 3. Magisk into `ramdisk_b`

Honor's lk merges `ramdisk_b` (boot v4 format, `kernel_size=0`, real `/init` ~2.6 MB) into the initrd,
overriding the boot image's `/init`. Patch `ramdisk_b` with Magisk's `boot_patch.sh` (**v27.0**), flash it,
and Magisk starts normally.

---

## Steps (summary)

1. Back up everything (lk_a/b, boot_a/b, ramdisk_a/b, seccfg, vbmeta_b, RPMB, boot LUNs).
2. `mtk da seccfg unlock` → verify `img_auth_required = 0` in expdb.
3. `python tools/lk_unlock_patch.py --in lk_b.img --check` then `--out lk_b_unlock.img`; flash `lk_b` via BROM.
4. Patch stock `ramdisk_b.img` with Magisk v27 `boot_patch.sh` on-device; flash the output via BROM.
5. Reboot; verify `su -c id` → uid 0. Optionally hide root with Zygisk + Zygisk Assistant (DenyList).

## Rollback

Flash back stock `lk_b` + stock `ramdisk_b` (+ stock `boot_b` if touched). Keep all backups.

## Known limitations

- fastboot stays locked (`getvar`/`flash` rejected); BROM is the only flashing channel.
- Magisk v31.x incompatible on this device (magiskd never starts); v27.0 works.
- Firmware-specific offsets; EOL device, no OTA.
- This is a vendor-policy + binary-patch approach: no memory corruption, no kernel exploits.

## Locating offsets on another firmware

1. Find a cluster of related strings, e.g. `androidboot.verifiedbootstate=orange/yellow/red/green`.
2. Guess base `B`: code should contain 32-bit absolute values `B + offset[i]`.
   Enumerate all 32-bit words `W` in the image with `B = W - offset[0]` and check the other offsets exist.
3. From the matched references, locate the Thumb functions using the PC-relative
   `ldr rX, [pc, #imm]; add rX, pc` pattern.
4. Verify original bytes before patching; register allocation may change between builds.

## Disclaimer

For research/education on devices **you own**. No vendor binaries included. Authors are not responsible
for damage, data loss or warranty issues. Do not use on devices you are not authorized to modify.
