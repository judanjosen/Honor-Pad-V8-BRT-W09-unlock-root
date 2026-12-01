# 荣耀平板 V8（BRT-W09）解锁与永久 Root 记录：绕到 preloader 后面去

> 写在前面：本文针对的是 **自有设备** 的技术研究。所有镜像均需从自己设备 dump，文中不提供任何厂商文件。
> 操作有变砖风险，请先完整备份，并具备从 BROM 恢复的能力。

---

## 背景：官方把门焊死了

荣耀平板 V8（BRT-W09）用的是 MTK MT6893 系（平台代号 mt8797），MagicOS 6.1 / Android 12。
荣耀自 2018 年起停止发放解锁码，fastboot 里执行 `flashing unlock` 直接报"命令不允许"，
就算用第三方手段改写 seccfg 的 lock_state，fastboot 和系统也照样报 `USER LOCKED` ——
相当于官方把"解锁"这件事从策略层彻底锁死。

网上找不到任何这台机器的解锁或 root 方案。社区里能查到的，基本都停在
"seccfg 改了但没用"或"Magisk 补丁 boot 被 AVB 拒绝"这一步。

既然正门封死，我们换一个思路：**不跟 lk 硬碰，从它上游的 preloader 下手。**

---

## 结论先行

本方案不需要漏洞利用（没有内存破坏、没有提权链），核心是 **一个厂商策略缺陷 + lk 二进制补丁**：

1. **preloader 在 seccfg 解锁态下会跳过 lk 验签**；
2. 因此可以**直接改写 lk**，让 lk 认为设备已解锁、放行未签名的 boot；
3. **Magisk 要打进 `ramdisk_b` 分区**—— Honor 的 lk 会做二次 ramdisk 合并，
   把 boot 镜像里的 init 覆盖掉，这是所有教程翻车的地方。

最终结果：`androidboot.verifiedbootstate=orange`（开机黄字），Magisk 永久 root，重启保持。

---

## 原理：三个关键发现

### ① preloader 其实认 seccfg

用 BROM + mtkclient 写入 `lock_state = 3`（LKS_UNLOCK）后再启动，preloader 日志里出现：

```
[SEC_POLICY] lock_state = 0x3
[PART] img_auth_required = 0
```

意思是：**lk 等镜像不再需要证书验签**。
为了确认不是"证书解析被绕过"，我们做了对照实验——只改 lk 里一个字节、证书原样不动，设备照样能启动。
所以结论明确：这是 preloader 主动跳过了验签，而不是攻击了什么签名校验。

顺便解释了一个现象：为什么之前改 seccfg 没用？因为 **lk 自己不认 seccfg**（fastboot 的"假解锁"），
但 **preloader 认**——门其实在上一层开着。

### ② lk 的 AVB 判定可以被一行代码放行

lk 里带着完整的 libavb。boot 被 Magisk 改过之后会出现：

```
avb_slot_verify.c : ERROR: boot_b : Hash of data does not match digest in descriptor
avb verify failed: 3
[AVB20] lock_state = 0x0
```

然后红屏停机（"Your device has failed verification"）。

我们通过字符串引用反推，定位到了 lk 的链接基址（本固件 `0x4820b00c`）和锁状态读取函数
（返回 `*(u32*)(ctx+0x104)==1`）。把它改成恒返回 1（已解锁），AVB 校验失败就被放行，
开机显示 orange 警告后正常进入系统。

具体补丁（文件偏移 = `0x200 + (VA - 0x4820b00c)`）：

| VA | 原始字节 | 改成 | 作用 |
|---|---|---|---|
| `0x4824cbb8` | `08 b5 01 f0` | `01 20 70 47`（`movs r0,#1; bx lr`） | 锁状态读取恒返回已解锁 |
| `0x482b29f6` | `01 28 08 bf 20 60` | `01 20 20 60 00 bf` | `[AVB20]` 处强制 out=1（保险） |

补丁脚本带原始字节校验，换固件时先 `--check`，不匹配会拒绝写入。

### ③ Magisk 必须打进 `ramdisk_b`，而且只能用 v27

这是最坑的一步。把 Magisk 补丁的 boot 刷进 boot 分区，Magisk 就是起不来。
原因藏在 lk 的日志里：

```
[RAMDISK_M] validate 2nd ramdisk
[RAMDISK_M] total_cpio_merged_size: ...
```

Honor 的 lk 会把 **`ramdisk_b` 分区**（boot v4 格式、kernel_size=0，里面是真正的 2.6MB `/init`）
合并进 initrd，**覆盖 boot 镜像里的 init**。我们打的 magiskinit 就这样被顶掉了。

正确做法：用 Magisk 的 `boot_patch.sh` 直接补 `ramdisk_b`。
另外实测 **Magisk v31.x 不兼容**（magiskinit 第一阶段跑了，magiskd 永远不启动），
**v27.0 一次成功**。

---

## 操作步骤（概要）

> 路径、分区名按自己 dump 的结果替换。

### 0. 备份（最重要）

```bash
mtk r lk_a lk_a.img ; mtk r lk_b lk_b.img
mtk r boot_b boot_b.img ; mtk r ramdisk_b ramdisk_b.img
mtk r seccfg seccfg.img ; mtk r vbmeta_b vbmeta_b.img
# 加全分区 mtk rl、RPMB、UFS 启动 LUN
```

### 1. 解锁 seccfg（让 preloader 跳验）

```bash
mtk da seccfg unlock
```

之后 dump expdb 确认 `img_auth_required = 0`。

### 2. 打 lk 补丁并刷入

```bash
python tools/lk_unlock_patch.py --in lk_b.img --check
python tools/lk_unlock_patch.py --in lk_b.img --out lk_b_unlock.img
# BROM 里执行：w lk_b lk_b_unlock.img
```

### 3. 生成并刷入 Magisk 补丁的 ramdisk_b

1. 从 **Magisk v27.0** APK 解出 `boot_patch.sh`、`util_functions.sh`、
   `magiskinit / magisk64 / magisk32 / magiskboot / stub.apk`（lib 目录里的 so 改名即可）；
2. 设备上执行（adb shell 即可，无需 root）：

```sh
cd /data/local/tmp/mp && sh boot_patch.sh ramdisk_b.img
# 产物 new-boot.img，注意检查是否仍为 2MB 以内
```

3. pull 出来，BROM 里 `w ramdisk_b new-boot.img`；
4. 重启验证：

```sh
su -c id        # uid=0(root)
```

### 4. 可选：隐藏

启用 Magisk Zygisk，安装 **Zygisk Assistant**（Shamiko 已下架，这是替代品），
在 DenyList 里勾选需要防检测的应用。
注意：该模块会把 `ro.boot.verifiedbootstate` 等属性全局伪装成 green/locked——**是伪装，不是解锁丢了**。

---

## 回滚

把 stock 的 `lk_b`、`ramdisk_b`（和动过的 `boot_b`）BROM 写回即可，设备回到原厂未解锁状态。
不要把备份弄丢。

## 常见问题

**Q：为什么 fastboot 还是不行？**
A：fastboot 的刷写策略在 lk 里是另一套判断，我们改的是 AVB 验证路径。所有刷写走 BROM。

**Q：能不能换新版 Magisk？**
A：v31.x 实测 magiskd 起不来；请用 v27.0。以后换版本同样对 `ramdisk_b` 重新打补丁即可。

**Q：能不能用 KernelSU / APatch？**
A：本机 stock 内核不具备条件（KPROBES 未开、MODVERSIONS/SIG_FORCE 阻断 LKM、KALLSYMS_ALL 未开），
APatch 实测无法启动。Magisk 是目前可行解。

**Q：安全吗？**
A：改的是 lk 的行为，相当于让设备"认为"自己是解锁状态；没有引入内存漏洞利用。
但被修改的引导链本身意味着风险和官方保修问题，请自行权衡。

---

## 声明

本文仅供自有设备的研究与学习。请勿用于自己无处理权的设备。
按本文操作造成的任何后果由操作者自行承担。
