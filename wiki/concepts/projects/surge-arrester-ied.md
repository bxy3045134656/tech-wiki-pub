---
title: SurgeArresterIED（K112 避雷器在线监测 IED）
category: project
project: SurgeArresterIED
tags: [嵌入式, RK3568, 嘉立创EDA, 485, IEC61850, 麒麟, Qt5, PCB]
created: 2026-12-02
origin: refined-from-chat
sources_count: 10
---

# SurgeArresterIED（K112 避雷器在线监测 IED）

## 项目概述

220kV 青龙湖站招标项目 K112：避雷器在线监测系统，三台设备——避雷器在线监测装置（现场采全电流/阻性电流/动作次数）、母线电压检测装置、IED。IED 汇总前两者数据做分析，经 A/B 网口对外提供 IEC 61850 MMS 服务。用户独揽 IED 的 **PCB 硬件 + 固件 + 上位机** 三块工作。

交付链路（2026-11-25 客户对接定稿）：**采样单元/电压单元 →(RS485)→ IED →(以太网 61850)→ 麒麟工控机采集服务 → 工控机软件作为 MMS 服务端 → 远动网关(MMS 客户端) → 集控**。

## 硬件与架构

### 主控与核心板

| 项 | 值 |
|---|---|
| 核心板 | 正点原子 **ATK-CLRK3568B（BTB 版）**，RK3568J 工业级 −40~+85℃ |
| 连接器 | 4× 广濑 **DF40C-80DS-0.4V(51)**，320 pin，0.4mm，60×45mm；立创 C312960（Extended） |
| 输入 | 载板供 5.0V + 3.3V 两路（VCC5V0_SYS=D41~45、VCC3V3_SYS=D36~40，**底板视角脚号**） |
| 引出 | VCC_3V3(D47)、VCC_1V8(D46) 是核心板 PMIC **输出**，不是输入 |
| 载板尺寸 | 200×150mm，4 层 1.6mm：Top / Inner1 = GND 平面 / Inner2 = 电源平面 / Bottom |

### 关键器件

| 功能 | 器件 | 备注 |
|---|---|---|
| 5V→3.3V | MP2315SGJ-Z（C3031493） | 3A 同步 Buck，R1/R2 = 68K/22K → 3.27V |
| 电口 PHY ×2 | **YT8531DH-CA**（C39832141） | 工业级 −40~+85℃；内部 LDO，**不需外部 1.1V 轨** |
| RJ45 ×2 | **HR913550AE**（C192706） | 百兆、内置变压器、内置 75Ω/1000pF、−40~+85℃ |
| 隔离 485 ×8 | **CA-IS3082WX**（C970942，SOIC-16） | 500kbps，5kVrms，pin7=GNDA |
| 485 隔离电源 | MORNSUN **H0505S-2WR2**（C2911678，SIP7） | 4200VAC/6000VDC，2W/400mA；**每 2 路一颗，共 2 颗（4× 方案未落 EDA）** |
| 隔离侧 5V LDO | TPRT9013-50GB（C20617298） | 每组 485 一颗（U19/U20），把不稳压的 H0505S 输出稳到 5V |
| 485 自动方向 | 2SK3018 + 2 电阻 | TXD 驱动，不占 GPIO |
| 1.8→3.3V 电平 | SN74AXC1T45DBVR（C2677376） | 仅第 6 路 485（UART8_M0 在 VCCIO4=1.8V 域） |
| 复位 | U1 TPS3828-33（开漏） | 只做 3.3V 监控 + 手动复位，WDI 悬空 |
| 外部看门狗 | U2 MAX6369KA+T（C128613） | SET=111 → 宽限 60~180s + 超时 60~180s |
| 面板灯驱动 | ULN2003AIDR（C94832） | 5V 强驱动，GPIO 高 = 亮 |
| 面板接口 | J9 = 2×7 IDC（AWHW 14G-0202-T），F18 = 0.2A PTC |
| 485 端子 | 2× KF2EDGR-3.81-10P（C441179）+ KF2EDGR-5.08-2P（C441204） | 每端子 4 路 A/B + 9/10 = 隔离地 |

### 8 路 485 的 UART 分配

UART2_M0 / 3_M1 / 4_M1 / 5_M1 / 7_M1 / 8_M0（1.8V，经 U17/U18 转换）/ 9_M1 / 0。第二块底板 8 路 485 单向/双向组合 24/24 全 PASS。每路带：PTC SMD1206P010TF、SM712 TVS、120Ω 终端（RT1~8，1210/0.5W C122363）、510Ω 失效保护偏置（R106~R121，0805/0.5W C543456）。

### 核心板 BTB 脚号（常用）

| 信号 | 底板脚号 |
|---|---|
| VCC3V3_SYS / VCC5V0_SYS | D36~40 / D41~45 |
| VCC_3V3（PMIC 输出） / VCC_1V8（PMIC 输出） | D47 / D46 |
| EXT_EN / PWRON_KEY / RESETn / UPDATE | D49 / D50 / D51 / D52 |
| WD_FEED（GPIO0_D4） | A49 |
| EXP_IO8（GPIO3_B5，3.3V） | A50 → J4.5 |
| 调试串口 UART6_M1 TX/RX | B10 / B9 |
| GMAC1 MDIO/MDC_M1 | A23 / A24 |
| GMAC0 时钟脚 | B66（MCLKINOUT）、B67（REFCLKO_25M） |
| I2C1 SCL/SDA | C43 / C44 |

## 关键技术点

### 1. RS485 帧协议（南向，自定义）

- 帧格式：`A5 | addr | cmd | len | payload | CRC16-MODBUS`；消息类型 SYNC / CUR / VOL。
- **帧长度契约：CUR = 56 字节，VOL = 47 字节**（与 moa_frames.h 结构体宽度自洽；计划文档里的 52/44 是错的）。
- 地址路由：1..9 = 电流单元（组0/1/2 的 A/B/C），10..11 = 电压单元（母线 0/1）；`poll.0..10` 配置可重映射；**地址 0 = 该单元未接，跳过不发问询**。
- 半双工一问一答，默认应答超时 `MOA_SOUTH_REPLY_TIMEOUT_MS = 50`。
- **9600bps 下 56 字节 payload 帧需 ~65ms，50ms 超时必然收不到** → 用 115200（协议默认值），或把 `link.N.reply_timeout_ms` 设到 150~200。
- 接收端坏字节/坏 CRC 静默重同步并计数（dropped / bad_frames），不返回负值。

### 2. IEC 61850 模型（Q/GDW 616）

- `61850模型/gen_icd.py` 生成 MOA_IED.icd + 点表.csv，2232 个 DA 校验通过。
- 模型 = **ZSAR×3 组（A/B/C 相）+ BusMMXU×2 + TVTR + AlmGGIO/DevStaGGIO**（南瑞 JSJC_MO 的 SSAR 模型仅作竞品参照）。
- IED 名：**KGT_MOA**（公司名缩写 + MOA）；MMS 域 = IED 名 + LD `MONT` = **KGT_MOAMONT**。改名只改 `gen_icd.py`，代码用 `iedModel.name` 动态取。
- RCB：urcbAin01/02（非缓存遥测）+ brcbAlarm01 / brcbWarning01 / brcbDin01（缓存告警）等。
- 点表：123 行 CSV 展开 phsA/B/C → **175 个测点**（MX 83 / ST 77 / SP 15）。
- IED 名为模板名时（旧 TEMPLATE），库内点 ref 前缀为 `MONT/ZSAR1.xxx`（collector 会剥掉 IED 名）。

### 3. 对外上送（2026-11-25 重构职责）

- **不再由 IED 直接外送**；麒麟工控机软件作为 MMS 服务端，远动网关作 MMS 客户端主动连接。
- 两组避雷器暂按"一台 IED 运行 + 一台人工换装备机"配置。
- 待业主/远动确认：二区网关接入点、谁发起 MMS 连接、目标点表、**避雷器动作是否需要逐条带时标上送**（现有前端只有整组累计次数 + 最近一次动作时间）。
- 现有 ICD/点表先作"IED 侧参考版"发厂家审阅，正式出口 ICD 由业主确认后另出。

### 4. 同步与授时

- 相位同步：IED **发**差分同步脉冲（核心差异化，目标端子处 ≤3μs），485 广播同步帧作备份；本版载板**无 B 码/同步脉冲硬件**，`sync_pulse_stub` 为空实现，`sync.gpio_chip` 留空 = 不发硬件脉冲。
- 对时：IED **收**（IRIG-B/SNTP），方向与上面相反。
- 2026-11-27 新需求（PTP/IEEE 1588）：硬件条件具备——YT8531DH 支持 Sync-E，硬件时间戳由 RK3568J 以太网控制器提供；6.1.141 镜像已启用 PTP 时钟与驱动。上板用 `ethtool -T eth0/eth1` 验证硬件收发时间戳。若站方要求 PTP，需确认版本与允许误差（电力行业参考 IEC/IEEE 61850-9-3）。

### 5. 以太网 PHY 配置

- PHY 地址 **0x01**（PHYAD0 上拉、PHYAD1/2 下拉 4.7k）。
- **本板 strap：RXDLY=0、TXDLY=0、PLLOFF=1（PLL 开）** → dts 用 `phy-mode = "rgmii"`，延时必须在 **MAC 侧**给 `tx_delay`/`rx_delay`（起调 0x3c/0x2f、0x4f/0x26），**不能用 rgmii-id**。
- 时钟方向：**第一版走 `clock_in_out = "output"`**（125M 由 RK3568 内部 PLL 出）；预留 input 回退 R74/R75 = 100Ω 0402 NS（跨 PHY0_CLKOUT↔GMAC0_MCLKINOUT、PHY1_CLKOUT↔GMAC1_MCLKINOUT_M1）。
- 本板 J5/J6 只接 2 对 MDI（百兆），**验证判据是 ethtool 100Mb/s**，不要用 1000M 判定。
- pinctrl 里不要加 `gmac0_clkinout`。

### 6. 看门狗与复位架构（方案 A，双层）

| 层级 | 器件 | 职责 |
|---|---|---|
| 欠压/手动 | U1 TPS3828 | 3.3V 监控 + SW1 手动复位；WDI 悬空（内部自触发，1.6s 狗禁用） |
| 外部狗 | U2 MAX6369（SET=111） | 60~180s 宽限 + 60~180s 超时；WDO#→MR_N |
| 内部狗 | RK3568 WDT | 1~2s，管运行期挂死 |

- **U2 必须喂狗**：宽限期过后不翻转即整机复位；MASKROM/烧录阶段无人喂 → **单次烧录窗口 2~6 分钟**。
- **WDI 输入必须 3.3V 域**：MAX6369 VIH = 0.8×VCC = 2.64V。
- 喂狗语义：挂在**业务心跳**（一轮 8 路轮询完成翻一次），tWD 取 2~3× 最坏一圈时间；不喂在独立线程。
- 软件没法禁用这颗狗（SET 三脚直连 +3V3），只能拆 U2 或抬 pin7（WDO#）。

### 7. 485 隔离与地架构

- 四个地：GND（数字）、GND_IN（经 L1 共模）、GND_ISO_G1/G2（485 现场侧）、SHIELD（RJ45 壳）。
- **G1/G2 互连**：不加 0Ω（现场地电位差会形成环流）；组间隔离 127mil（非安规等级，同组 4 路共地）。
- **J7/J8 的 9/10 ≠ shell**，短接会把 485 隔离旁路。
- RJ45 壳 → SHIELD → **R73 1MΩ ∥ C63 1nF/2kV** → GND；RJ45 区外层不铺 GND（避免旁路泄放网络）。
- 主隔离带：GND↔G1/G2 开敞 **272/255mil**；U6/U4（H0505S SIP7）局部 **195mil**（模块物理上限 229mil，6.4mm 做不到）。

### 8. 固件/BSP（Linux 6.1）

- SDK：ATK Linux 6.1 SDK v1.2.0，顶层 `rk3568-alientek-moa.dts` + `moa-carrier.dtsi`。
- 控制台：console = **UART6_M1 @115200**（J2 1×3 排针）；U-Boot 必须 `CONFIG_ROCKCHIP_UART_MUX_SEL_M=1`，`&uart6` 删 pinctrl，`/fiq-debugger` 节点整删。
- 内核 cmdline 必须 **`CONFIG_CMDLINE_FORCE=y` + 写死 `CONFIG_CMDLINE="console=ttyS6,115200n8 root=PARTUUID=614e0000-0000 rw rootwait ignore_loglevel"`**（改分区布局要同步重编内核）。
- 需删除/禁用的厂商节点：`leds/work`(GPIO0_C0=485 CH8 RX)、`spdif_8ch`(GPIO3_C5=CH5 RX)、`vcc3v3_pcie`(GPIO0_D4=WD_FEED)、`wireless_wlan/bluetooth`、`adc_keys` 等。
- USB 设备口（ADB）dwc3 写法：`phys=<&u2phy0_otg>` + `phy-names="usb2-phy"` + `maximum-speed="high-speed"` + `snps,dis_u2_susphy_quirk`，`dr_mode` 保持 otg。
- **UART_READY（GPIO3_B4 / 全局 108）必须拉高**，否则 8 路 485 收发器 DE 被与门封住，只收不发。
- 面板灯 GPIO：RUN=GPIO0_A5(C34)、FAULT=GPIO0_C4(C40)、SPARE1=A6(C33)、SPARE2=D3(C32)、COM=C5(C38)、ALM=C7(C39)。
- 服务化：本 rootfs 无 systemd，用 `/etc/init.d/S03moaied`（busybox 风格）；stdout 必须 `setvbuf(stdout, NULL, _IOLBF, 0)` 否则日志长时间不落盘。

### 9. 麒麟工控机上位机部署

| 项 | 值 |
|---|---|
| 机型 | 联想 IPC-830，Intel i5-6500，x86_64 |
| 系统 | 银河麒麟桌面 V10 SP1 2403（保留预装） |
| Qt | 实机 **5.12.12**（工程原要求 5.15，需兼容/独立打包） |
| 组件 | `moa-collector`（采集服务，systemd）+ `moa-hmi`（Qt 界面）+ 回环模拟器 |
| 安装 | 源码在工控机原生编译；KYSEC 拦截新二进制 → `sudo /usr/sbin/kysec_set -n exectl -v verified -f <file-list>` 授权 |
| 交付 | 离线包 `moa-monitoring-kylin-2403-amd64.tar.gz` + sha256 + 一键安装脚本，含 Qt 运行库 |
| 默认值 | 端口 102；IED 地址 192.168.20.202（历史联调值，待现网核对） |

- 工控机对外：MMS 服务端（见技术点 3）。
- 现场总览页判据：域名动态取，先要求 `model_domain` 非空，再从实际测点找 `ZSAR1.` 前缀（兼容 `MONT/`、`KGT_MOAMONT/`）。

### 10. PCB 关键规则

- 间距：线-线 6mil、线/焊盘 6mil（0.4mm BTB 锁死）、铜皮 10mil、板边 11.8mil。
- 过孔：规则 0.45/0.20mm，信号孔 8/18 mil，缝合孔 24/12mil；嘉立创 4 层内径 0.2 不收小孔费（实测 ¥286.55 无附加）。
- 差分对 8/8mil（MDI≈100Ω、USB≈90Ω），对内 ≤10mil；RGMII 等长组最终 spread 2.99/3.67/7.57/8.48 mil。
- 内电层改完必须 **Shift+B 重建所有铺铜**（DRC 0mil Plane-Via 报错专指未重建）。
- 晶振 X1/X2：顶层 NO_FILLS+NO_POURS 禁布，**不挖内层 GND**、不勾 NO_WIRES。

## 踩过的坑

- **板子每 70~90s 自复位** → U2 MAX6369 WDI 接在 GPIO0_D4（PMUIO2 域实测仅 **1.8V**），VIH 2.64V 认不到；内核 io-domains 报 3.3V 只是声明值 → 抬 U2.WDI 飞 **J4.5=EXP_IO8（GPIO3_B5，3.3V）**，1Hz 喂狗后稳定 272s+。不能直接短接 J4.5↔J4.6（3.3V 灌 1.8V 脚）。
- **烧完自编 6.1 后 J2 无输出、无 ADB、每 2~6 分钟复位** → RK U-Boot 的 `env_update("bootargs")` 覆盖 DTB `/chosen/bootargs`，console 错（无串口）+ root= 错（rootfs 挂不上 panic） → 内核 defconfig 加 `CONFIG_CMDLINE_FORCE`。
- **改 `kernel/.config` 无效** → `build.sh kernel-6.1` / `build.sh uboot` 都会重跑 `<board>_defconfig` 冲掉 → 必须改 `arch/arm64/configs/alientek_rk3568_defconfig`（uboot 同理）。
- **ADB 起不来：`dwc3: failed to enable ep0out` / `failed to initialize core`** → 缺 `phys` + `maximum-speed` + `dis_u2_susphy_quirk`（照抄 rk3568-iotest）。
- **Rockusb 读出来全是 0xCC** → `RKUSB_READ_LIMIT_ADDR = 32*2048` 扇区，32MiB 以上不可读，工具照样报 100% → 备份走 ADB dd（`adb shell -T -x "dd ... | gzip -c | base64"`）。
- **串口控制台没字** → XCOM V2.8 无 1.5M 档 + U-Boot 覆盖 bootargs 双重叠加；另 CMSIS-DAP 的虚拟 COM 不是 USB-TTL。J2.1 空闲 3.3V 不能证明系统起来了（串口驱动探测就会拉高）。
- **eth1(J6) PHY 不上 MDIO（0~7 地址全 missing）** → 第二块底板同镜像正常 → 首板 U9/X2 器件故障，设计无误。
- **首板 CH6 只发不收** → 第二板 24/24 全 PASS → 首板 U15(CA-IS3082WX) 驱动器坏，器件级故障。
- **9600 波特率下 IED 全 0、两端 fe 计数上涨** → 帧在该速率下传输时间 > 50ms 应答超时，链路通但数据丢 → 115200 或放宽 reply_timeout。
- **PC 侧 CH343 一直收不到 485** → 换 FTDI FT232（VID 0403:6001）一切正常。
- **相位注入 C 相结果负阻性** → sim 的 `--unit ...:PHASE` 是绝对相位（相对 U_A），IED 算 i - bus_angle；C 相要给 80° 应注入 200°。
- **上位机"现场总览"不显示** → 只在 MMS 域 == `JSJC_MO_MONTMONT` 时激活；我们是 `TEMPLATEMONT` → 域名动态取 + 按自有模型建卡。
- **麒麟 V10 SP1 apt 找不到 cmake / qtbase5-dev** → 软件源未配全；KYSEC 对新建二进制默认 `Permission denied`，需管理员 kysec_set 授权。
- **EasyEDA：`sch_PrimitiveWire.create(pts)` 只取前两点** → 多段折线被截断，必须逐段建 2 点导线。
- **EasyEDA：PHY 复用脚拆成两个网络名** → 6 条 RGMII RX + 2 条 LED 断线；同脚既挂信号又挂 strap 的必须共用一个网络名。
- **EasyEDA：`pcb_PrimitiveVia.modify({diameter})` 不落盘** → 返回成功但重开即回退，必须 delete + create。
- **EasyEDA：加完过孔 DRC 报 `Plane Zone (+3V3) to Via (GND): 0mil`** → 内电层未重建，不是间距问题 → 用户按 Shift+B。
- **EasyEDA：几何并查集不取整** → 浮点 300.00000000000006 导致 115 条网络误报 → 坐标 `Math.round(v+1e-6)`。
- **EasyEDA：`importChanges()` 只弹确认框不应用** → 必须在 UI 点"应用修改"。
- **MAX6369 SET=111 读成 60s/10s** → 表 1 是四型号并列，60s/60s 才是 6369 列（6373 才是 60s/10s）；6369 的 tDELAY ≡ tWD，做不到"短超时+长宽限"。
- **设计评审被推翻的两条**：VCC_3V3(D47) 不是输入而是 PMIC 输出（官方电源框图 Switch1）；U5 3A 裕量不是"薄"（核心板 ≤2.0W）。

## 最终状态

**硬件**：首板 2026-11-20 到货，电源/核心板 1.8V 正常、J3 Type-C 烧录通。6.1 系统启动、J2 控制台、ADB、eth0(J5) 100M 双向 ping 均通；8 路 485 在第二块底板 24/24 全 PASS；外部看门狗改造后稳定运行。PCB 已投两批，DRC 0 error（余晶振禁布区已知误报）。

**IED 软件**：aarch64 交叉编译产包成功，`/opt/moa` 部署，61850 读写/报告（urcbAin01 2s 周期、brcbWarning01）实测通过；真 485 从站模拟器 + PTY 8 链路全链验证通过；IED 改名 KGT_MOA 完成；服务化 `S03moaied` 已上板自启。

**上位机**：麒麟 V10 SP1 2403 实机安装成功（Qt 5.12.12），13 项测试全过，离线包 + 一键安装脚本已出，桌面快捷方式/新图标/默认值已更新。真实 IED 接入联调仍待验证（工控机 eno1 当时无 IP）。

**未完成**：4× 独立隔离地方案未落 EDA；同步脉冲硬件本版缺失（`sync_pulse_stub`）；逐次动作事件记录（若集控要求）；面板灯 DTS 映射 4 处错位未改；工控机对外 MMS 服务端出口模型待与远动厂家联调。

## 来源

- qoder/PROJECT-MEMORY.md（D--desk-SurgeArresterIED 项目记忆全集）
- qoder/md/2026-11/2026-11-10_读取 D-desk-SurgeArresterIED避雷器在线检测项_bdb03ccf.md
- pcb-hardware/archive/qoder/md/2026-10/2026-10-29_连接嘉立创EDA 然后呢 看一下 485 第二路PCB 的_8e8fea66.md
- pcb-hardware/archive/qoder/md/2026-10/2026-10-09_按照plan b 开干 我是不是得先给你选型核心板_65b4e8e3.md
- pcb-hardware/archive/codex/2026-11/2026-11-20_我现在板子回来了 然后呢 进行了初步 电源测试都没问题 核心板出 1.8V 也有_01a1f829.md
- codex/2026-11/2026-11-25_这是最新和客户对接的结果，咱们就负责 IED 包括传到 麒麟工控机 然后工控机_01a210c0.md
- codex/2026-11/2026-11-27_有一个新的需求 咱们的这个 网口 芯片支持PTP 还是什么协议吗 好像是 授时功_01a21c13.md
- codex/2026-12/2026-12-01_这个是沟通的远动厂家 ，你看看行不行 image name=[Image #1_01a22ef9.md
- codex/2026-12/2026-12-02_OK！！ ssh 已经连接 工控机！！ 可以把软件安装过去调试了！_01a234ba.md
- codex/2026-11/2026-11-30_我看到了 麒麟系统是基于linux 开发是吧，但是它分为好几个系统，具体咱们用哪_01a22af8.md
