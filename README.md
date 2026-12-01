# Honor Pad V8 (BRT-W09) 解锁 + Root —— 方法记录

> ⚠️ **免责声明（务必阅读）**：仅供**自有设备**的技术研究；不含任何厂商镜像/密钥；修改引导链有变砖与保修风险，操作者自行承担全部后果；禁止用于未授权设备、禁止收费服务、遵守当地法律。全文见 [DISCLAIMER.md](DISCLAIMER.md)。
>
> **适用范围**：Honor Pad V8（BRT-W09），MTK MT6893 系（平台内部代号 mt8797 / Kompanio 1300T），
> MagicOS 6.1 / Android 12，固件 **6.1.0.245C00**（preloader 2025-09-16 编译，安全补丁 2025-03）。
> 其他机型/固件可参考思路，但 **lk 偏移必须按自己固件重新定位**。
>
> **本文只发布方法与脚本，不包含任何厂商镜像**（lk/boot 等均属厂商版权物，
> 请自行从自己的设备 dump）。

---

## TL;DR

官方永久关闭了解锁渠道，fastboot `flashing unlock` 被 lk 策略拒绝。
本方案绕过该限制，**不修改 fastboot、不依赖未公开漏洞**，链路：

1. **preloader 在 seccfg 解锁态下跳过 lk 验签**（MTK SEC_POLICY：`lock_state=0x3 → img_auth_required=0`）；
2. 因此可以**改写 lk**：把 lk 的"锁状态读取函数"改成恒返回"已解锁"，让 lk 放行未签名的 boot；
3. **Magisk 注入点是独立的 `ramdisk_b` 分区**（Honor lk 会二次合并 ramdisk，"boot 镜像里的 init"会被覆盖）；
   使用 **Magisk v27.0**（v31.x 在该机上 magiskd 无法启动）。

结果：`androidboot.verifiedbootstate=orange`、`flash.locked=0`，Magisk 永久 root（重启保持）。

> 注意：`fastboot` 的查询与刷写在 lk 层面仍然锁死，**所有刷写走 BROM + mtkclient**。

---

## 前置条件

- 能进入 **BROM**（关机后同时按住音量上+下再插 USB；或被 mtkclient 抓住 preloader 后 crash 进 BROM）；
- 使用 [mtkclient](https://github.com/bkerler/mtkclient)（本机已验证：kamakiri BROM 漏洞 + DA(DA1/DA2) + 官方 preloader 提供 EMI 数据）；
- **全部分区备份**（`mtk rl` + UFS 启动 LUN + RPMB），并验证 md5；
- 理解风险：改 lk 会导致启动校验旁路，操作失误可能无法开机（可从 BROM 恢复）。

---

## 原理（三步）

### 1. preloader 的验签策略

- lk 等镜像由 preloader 用 MTK cert（CERT1/CERT2）验签；
- 本机 `SBC/SLA/DAA` 全部熔断启用（`SBC enabled: True / Root cert required: True`）；
- 但 **seccfg 中的 `lock_state` 会影响策略**：先经 BROM 写入 `lock_state=3`（LKS_UNLOCK，mtkclient `da seccfg unlock`）后，
  preloader 日志变为：

  ```
  [SEC_POLICY] lock_state = 0x3
  [PART] img_auth_required = 0
  ```

  即 **不再要求 lk 的证书验签**。
- 对照实验：只改 lk 中 1 个字节（无证书改动）也能正常启动 → 证明确实是"跳验"而非"证书解析绕过"。

> 注意：`da seccfg unlock` 后 lk 自身（fastboot 层）仍无视该状态——这正是官方"假解锁"的表现。
> 但 **preloader 认它**，这是本方案的基石。

### 2. lk 的 AVB 校验与补丁

- lk 内含完整 libavb；boot 镜像被修改后会出现：

  ```
  avb_slot_verify.c : ERROR: boot_b : Hash of data does not match digest in descriptor
  avb verify failed: 3
  [AVB20] lock_state = 0x0
  ```
  随后红屏（"Your device has failed verification … need to be restored"）。

- lk 链接基址（本固件）：**0x4820b00c**（PIC 偏移式，运行时由 ATF 搬到 0x49000000）。
  推导方法：对同一段代码引用的多个 `androidboot.verifiedbootstate=...` 字符串做
  "基址联合一致性"搜索（详见本文末），可在其他固件上复现。

- 关键函数与补丁（文件偏移 = `0x200 + (VA - 0x4820b00c)`，0x200 是 lk 的 MKIMG 头）：

  | VA | 原始字节 | 补丁 | 含义 |
  |---|---|---|---|
  | `0x4824cbb8` | `08 b5 01 f0` | `01 20 70 47` | `movs r0,#1; bx lr` —— 锁状态读取器恒返回"已解锁" |
  | `0x482b29f6` | `01 28 08 bf 20 60` | `01 20 20 60 00 bf` | 强制 `[out]=1`（`[AVB20]` 日志同源） |

  仅补第一处即可生效；两处都补无副作用。

### 3. Magisk 注入点：`ramdisk_b`

- Honor lk 有**二级 ramdisk 合并**（logs：`[RAMDISK_M] total_cpio_merged_size`），
  把 `ramdisk_b` 分区（boot v4 格式、`kernel_size=0`，内含真实 `/init` 约 2.6MB）
  合并进内核 initrd，**覆盖 boot 镜像 ramdisk 内的 `/init`**；
- 只 patch `boot` 里的 ramdisk → magiskinit 不会执行（实测）；
- 正确做法：用 Magisk 的 `boot_patch.sh` 直接 patch **`ramdisk_b` 分区镜像**；
- **版本坑**：Magisk **v31.1**（App 或命令行）→ magiskinit 第一阶段执行（tmpfs/rc magic mount 都在）
  但 **magiskd 永不启动**；**v27.0 正常**。请用 v27。

---

## 操作步骤（概要）

> 所有步骤都要先做好备份。以下命令中的文件路径按自己环境修改。

### 0. 备份

```bash
# 关键分区（至少）
mtk r lk_a lk_a.img ; mtk r lk_b lk_b.img
mtk r boot_b boot_b.img ; mtk r ramdisk_b ramdisk_b.img
mtk r seccfg seccfg.img ; mtk r vbmeta_b vbmeta_b.img
# 以及 RPMB / 全分区（mtk rl）/ UFS 启动 LUN（lu_boot1/2）
```

### 1. seccfg 解锁（让 preloader 跳验）

```bash
mtk da seccfg unlock
```

验证：下次启动后 dump expdb，`[SEC_POLICY] img_auth_required = 0`。

### 2. lk 打补丁并刷入

```bash
python tools/lk_unlock_patch.py --in lk_b.img --check     # 先校验偏移匹配
python tools/lk_unlock_patch.py --in lk_b.img --out lk_b_unlock.img
# mtkclient 写回（BROM）：
#   w lk_b D:/path/lk_b_unlock.img
```

刷完后设备仍可正常开机（此时 Magisk 尚未注入），可先用未改动的 boot 验证稳定性。

### 3. Magisk 注入 ramdisk_b

1. 把 `ramdisk_b.img`（stock）push 到设备，如 `/data/local/tmp/`；
2. 从 Magisk **v27.0** APK 中解出：`boot_patch.sh`、`util_functions.sh`、`libmagiskinit.so→magiskinit`、
   `libmagisk64.so→magisk64`、`libmagisk32.so→magisk32`、`libmagiskboot.so→magiskboot`、`assets/stub.apk→stub.apk`；
3. 设备上执行（shell 即可，无需 root）：

   ```sh
   cd /data/local/tmp/mp && sh boot_patch.sh ramdisk_b.img
   # 产物 new-boot.img（2MB 机内容易恰好装满，注意检查体积）
   ```

4. pull 出 `new-boot.img`，BROM 写回 `ramdisk_b`；
5. 重启，验证：

   ```sh
   su -c id        # uid=0(root) context=u:r:magisk:s0
   getprop ro.boot.verifiedbootstate   # orange（注意：装了隐藏模块后可能被 resetprop 伪装成 green）
   ```

### 4. （可选）隐藏

- 启用 Magisk Zygisk + 安装 [Zygisk Assistant](https://github.com/snake-4/Zygisk-Assistant)
  （Shamiko 仓库已下架），在 DenyList 中勾选需隐藏的应用；
- 该模块会用 resetprop 把 `ro.boot.verifiedbootstate/flash.locked` 等**全局伪装为 locked/green**，
  属正常行为，真实 cmdline 仍是 orange。

---

## 回滚

- 恢复 stock `lk_b` + stock `ramdisk_b` + stock `boot_b`（BROM 写入即可），设备回到未解锁未 root 状态；
- **注意**：只回退 lk 而不回退 ramdisk_b，会导致 Magisk 失效但可开机；只回退 ramdisk_b 而保留 lk，则仍是 orange 但无 root；
- 永远保留 stock 备份与全分区 dump。

## 已知限制

- fastboot 仍锁：`getvar` 全拒、`flash` 返回 `Command not allowed`；
- Magisk v31.x 不兼容（magiskd 不启动），v27.0 可用；
- 本机为授权解锁，未依赖任何内存破坏漏洞；换机型/固件需重新定位 lk 偏移；
- 若未来 OTA 更新 lk/preloader，本方案失效（本机已 EOL，无 OTA）。

## 免责声明

仅供自有设备的技术研究与学习；不对任何人因使用本方法导致的设备损坏、数据丢失或保修问题负责。
请勿用于未经授权的设备。本仓库不包含任何厂商版权文件。

---

## 附：lk 基址与补丁点定位方法（可迁移到其他固件）

1. 在 lk 镜像中找到一簇相关字符串，如 `androidboot.verifiedbootstate=orange/yellow/red/green`；
2. 假定 lk 基址 `B`，则代码里对这些字符串的引用应为 32 位绝对值 `B+offset[i]`；
3. 枚举镜像中所有 32 位字 `W`，令 `B = W - offset[0]`，检查其余 offset 对应值是否也存在——满足多数即命中；
4. 命中后即可反查引用该字符串的 Thumb 函数（`ldr rX,[pc,#imm]; add rX,pc` 模式），定位锁状态读取与日志函数；
5. 补丁前务必校验原始字节；不同编译可能改变寄存器分配，需重新确认指令语义。

（本次定位到的函数：锁状态读取器 `0x4824cbb8` 返回 `(*(u32*)(ctx+0x104)==1)`；
`[AVB20] lock_state` 日志 stub 位于 `0x482b29e8`。）
