# BROM/mtkclient 刷写示例（占位符，请按自己环境替换路径）

> 全部读写在 **BROM + DA** 下完成；`--preloader` 指向你自己固件的 preloader（用于 EMI 数据）。
> 先完成全分区备份，并逐项核对 md5 后再写入。

## 1. 让 preloader 跳过 lk 验签

```bash
python mtk.py da seccfg unlock
```

验证（下次正常启动后 dump expdb）：

```
r expdb expdb_dump.img
```

在 dump 中确认：`[SEC_POLICY] lock_state = 0x3` 且 `[PART] img_auth_required = 0`。

## 2. 写入打过补丁的 lk（务必先 --check）

```bash
python tools/lk_unlock_patch.py --in lk_b_stock.img --check
python tools/lk_unlock_patch.py --in lk_b_stock.img --out lk_b_unlock.img
```

mtkclient 脚本（BROM 会话中执行）：

```
w lk_b lk_b_unlock.img
r lk_b lk_b_readback.img
```

回读 md5 应与输入一致后再重启。

## 3. 写入 Magisk 补丁的 ramdisk_b

```
w ramdisk_b ramdisk_b_magisk_v27.img
r ramdisk_b ramdisk_b_readback.img
```

> Magisk 补丁请用 **v27.0** 的 `boot_patch.sh` 对本机 stock `ramdisk_b.img` 生成；
> v31.x 在该机上 magiskd 不启动。

## 4. 回滚

```
w lk_b lk_b_stock.img
w ramdisk_b ramdisk_b_stock.img
w boot_b boot_b_stock.img
```

## 5. 参考：mtkclient 全量备份

```bash
python mtk.py rl backup_dir
python mtk.py r rpmb rpmb_dump.bin --sector 0 --sectors 0x8000
# 以及 UFS boot LUN（lu_boot1/lu_boot2）——按 mtkclient 文档读取
```
