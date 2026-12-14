---
title: 绝缘油介损测量仪 V4.0（Oil_Dielectric_LossvPL_PS_V4.0）技术与踩坑沉淀
category: project
project: Oil_Dielectric_LossvPL_PS_V4.0
tags: [嵌入式, ZYNQ7020, Zynq, Vivado, Vitis, FIR, FFT, CORDIC, PCM4202, PCM1792A, Modbus, 高压, 校准, Flash]
created: 2026-12-02
origin: refined-from-chat
sources_count: 5
---

# 绝缘油介损测量仪 V4.0 技术与踩坑沉淀

## 项目概述

变压器油介损测量仪：测 tanδ、体积电阻率 ρ、空杯电容 C、高压直流。架构为 Zynq-7020 双处理器：PL 做 ADC 采集→FIFO→FIR→FFT/CORDIC，PS（Cortex-A9 裸机 standalone）做测试流程编排、校准、Flash 参数与 Modbus 从站；另有 GD32F103C8 加热板（独立工程 Oil_Dielectric_Loss_warmup），由 PS 经 UART1 下发目标温度，只做采样反馈与硬限位保护，不闭环控温。上位机为 Modbus 主机。

## 硬件与架构

### 器件与接口（以代码/实测为准）

| 器件/模块 | 型号/参数 | 说明 |
|---|---|---|
| 主控 | Xilinx ZYNQ7020（XC7Z020） | PS=Cortex-A9 裸机，Vitis 2020.2；PL=Vivado 2020.2 |
| 音频 ADC | PCM4202 | SCKI = 256×fs 单速率，fs = 5.76725 MHz / 256 = **22528.3203 Hz** |
| 音频 DAC | PCM1792/PCM1792A | 激励源：ROM 4096 点、每点 1 样本、LRCK 串行送 DAC |
| 加热板 MCU | GD32F103C8T6 | Keil ARMCC V5，Modbus RTU 从站（地址 0x01），120℃ 过温停机 |
| 通讯 | RS485/RS232 | **上位机 Modbus = UART0（PS）**；**加热板 = UART1**；232/485 由 AXI-GPIO mux 切换 |
| 高压 | ±500 V 直流，PID 闭环（正极性）/开环（负极性） | 见「高压与电阻率」 |

> ⚠ 待核实：任务背景提到 AD9248。在 V4.0 源码链路中实际采集芯片为 **PCM4202**（SCKI/BCK/LRCK 串行、256×fs），AD9248 仅出现在资料目录（`AD9248模块资料_V1.0`）中，未见其接入本工程 RTL。以代码为准。

### PL 数据通路

```
PCM4202 (2ch, I2S-like) ─► Async FIFO (4096×48bit) ─┬─► FIR (41 tap, 29 clk latency) ─► FFT 4096pt/2ch (radix_4_burst_io, BFP)
                                                    └─► FIR ─► CORDIC (Arc_Tan 相位 / Square_Root 有效值)
DC_Resistance.v（体积电阻率直流路径）──► AXI-Lite slv_reg
```

通道映射：**AD1 → 数据 ch0 → FFT CH0 = 参考通道（Cn）**；**AD0 → 数据 ch1 → FFT CH1 = 测试通道**。
RMS 输出：ch0 → slv_reg5（item=1），ch1 → slv_reg2（item=2）。

### 时钟链（全部由 MMCM 一个 IP 派生）

| 项 | 值 | 备注 |
|---|---|---|
| clk_in1 | 50 MHz（XDC `PACKAGE_PIN U18`） | 约束在 IP 自带 `SYS_CLK.xdc:56 create_clock -period 20.000`，**不在用户 XDC** |
| MULT_F / DIVCLK | 14.000 / 1 | VCO = 700 MHz |
| CLKOUT0_DIVIDE_F | **121.375** | clk_out1 = **5.76725 MHz** |
| CLKOUT1_DIVIDE | 14 | clk_out2 = 50 MHz（数据处理主时钟） |
| SCKI | 5.76725 MHz | → PCM4202（`o_pcm4202_scki_0/1`） |
| fs | **22528.3203 Hz** | = 5.76725e6 / 256 |
| BCK | 1.4418 MHz | = 64×fs，走非时钟专用脚 H15，XDC 有 `CLOCK_DEDICATED_ROUTE FALSE` |
| FFT bin 间隔 | **5.50008 Hz** | = fs / 4096 |
| 激励频率 | **55.0008 Hz = bin 10** | ROM 存 10 个周期 @ 4096 点 |

## 关键技术点

### 1. FFT/激励的相干性是结构保证

DAC ROM 的 4096 点与 FFT 的 4096 点用**同一时钟、同一点数** ⇒ 激励永远是窗口内整 10 个周期，与 MMCM 绝对精度无关，零泄漏。bin 9 = 49.501 Hz 是空 bin，bin 10 = 55.0008 Hz 才是激励。

`r_fft_index == 9` 判 valid 与数据寄存器差一拍，valid 拉高那拍数据已是 **bin 10** —— 这是正确行为，不要"修"成 8 或 10。锁到 bin 9 的症状：幅值 0.0001 量级、相位乱跳。

PS 侧频率外推：`phase_angle.c:135`、`sys.c:652` 都乘 `55.0 / target_freq`。

### 2. 批结构与测量窗口（DC/AC 路径）

| 参数 | 值 | 派生 |
|---|---|---|
| 单批样本数 | 4096 | `DC_Resistance.v` 每批平均 4096 个 ADC 样本 |
| 单批时长 | **181.816 ms** | 4096 / fs |
| 电阻率整相采集 | 54 批 = **9.818 s** | `RESISTANCE_SAMPLE_COUNT 54`；PL `r_test_cnt >= 54` |
| 介损/电容采集 | 104 帧 = **18.9 s** | PL `r_test_cnt >= 104`，PS `sample_count 104` |
| 批内 50Hz 周期数 | 9.0908（=100/11） | 非整数，直接平均消不掉工频 |

**AXI 寄存器是锁存而非 FIFO 弹出**：读 slv_reg1 只清 `resistance_data_ready`，数据本身不变。`wait_for_stable_resistance()`（5 ms 延时 + 连续 3 次相等）实质是"确认这 5 ms 内没来新批"，新批恰好到达就判不稳、丢掉这一批，随机丢率约 1~3%。

**PS 每批读 FIFO 会丢 1~2 个点**，且电网频率非精确 50.000 Hz ⇒ "每批整 4096 点、总窗口整周期"的前提不成立（见踩坑）。

### 3. 三个测试的定时器语义（30/30/60 s）

介损 `timer_start(30)`、空杯 `timer_start(30)`、电阻率 `timer_start(60)`，三者模式一致：

- 起算点 = **PL 开始采样那一刻**（电阻率在写完启采命令之后）；
- 到点动作只有"停表 + 关继电器 + 置 `test_state=2`"，**无超时报警/中断分支**；
- 因此 N 秒是**整循环最短时间**，超了不会失败（加长前面的相只会让最后一相"一进来就立刻结束"）；电阻率整条 ≈ 30 s（9.8×2 + 10 s 放电），phase3 里约 30 s 是白等（怀疑是给样品的沉降时间）。

**两类"放电"互不相干**：

1. 测试内部（`test_resistivity()` 的 `rho_phase == 1`）：关 S_500_DISCHAR 等**固定 10 s 硬编码**，不读 0x000D。
2. 独立放电命令：上位机 `test_control = 9` → `discharge_control()` → 用 **0x000D**（默认 60 s，用后立即恢复 60，"用完即焚"放在 state=0 保证只执行一次且紧急停机也不残留）。

### 4. CORDIC 相位差与"和 vs 差"

- `Phase_angle.v:108` 用 `r_phase_ch1 + r_phase_ch2`（相加，非相减），因 FFT 通道 2 输出被**共轭**（见踩坑），相加刚好抵消逐帧旋转；改成相减会让读数整体平移一个大常数，必须重做 item=3 校准，且共模相位漂移会放大 2 倍。
- 旧法相位经线性校准 `K·angle + B` 上报；CRM 路径做共轭修正（`CR_CH1_IM_SIGN = -1`）。
- 编译期默认 `ALGO_MODE_DEFAULT = 2`（新旧都跑），此时 `if (g_algo_mode == 1)` 不成立 ⇒ **上报的是旧法的和值**；只有 0x025B=1 才走 CRM。
- `cal_mode.h` 与 `calibration_defaults.h` 曾有各自默认值源，导致"改宏不生效"（Flash 空时后者覆盖前者），已统一为引用 `ALGO_MODE_DEFAULT`。

### 5. 高压与体积电阻率（ρ）机制

- **正极性**：PID 闭环（`control_voltage_to_target_poll()` 不收敛就 return），R 用 ADS1115 实测 `sig_voltage`（只读 AIN0）。
- **负极性**：**开环**（写 DAC 设定 + 非阻塞等待），R 用**设定值** `volume_voltage`。硬件原因：ADS1115 是对地单端（AINx-GND），读不了负压。
- 增益映射：`cur_gain==0` → ×1e-13 × `cal_gain0_k`；`==1` → ×1e-10 × `cal_gain1_k`；**≥2 无任何修正**。实际只用 0/1 两档，**0 = 最高阻档**。
- 换档判据：24 位满量程 **95.4% 才降档**（防削顶，不是最优档搜索）。
- 自动选档时机：**写 0x03 之后的 130 ms / 500 ms**（即 60 s 加压窗口的开头，看到的是加压 2~3 s 的电流，吸收尾巴还大 → 可能偏保守一档；5G 以上固定 gain0，只在 1~2 GΩ 边界保守）。
- 验收判据（`20260720KGT-太乙_出厂检验报告模板.xlsx` 的「参数配置」sheet）：ρ 相对 2%；介损 0.5% + 5e-5 绝对。ρ 公式 `ρ(Ω·m) = 0.113 × C0(pF) × R(Ω)`（0.113 = 1/ε0），与固件 `R×(C/8.85e-12)×1e-12` 等价。

### 6. 体积电阻率 ρ 现行采集方案（V4.2.0，2026-10-18 结案）

`RHO_NEW_ACQ_EN=1`，`test_resistivity_v2()`：

| 步骤 | 参数 |
|---|---|
| 加压（数据读走丢弃） | 60 s（从写 0x03 起算，实际加电压起约 62~63 s） |
| 信号采集 | **140 批 = 25.5 s** |
| 撤压等待 | 10 s |
| 零偏采集 | **110 批 = 20 s** |
| 求解 | 直流 + 趋势 + 50 Hz 正弦拟合（MAD 剔尖峰，7~20 批周期范围搜最优频率） |
| 结果 | `G真 = G测/k − goff` |

单极性 116 s，正负各一次约 4 分钟。实测 10M~200G ±500 V 正负 20 点全部合格；5G~100G 在 ±0.2% 内。负极性升压等待 `RHO_NEG_SETTLE_MS` 500→2000 ms；相间放电仍 10 s。

### 7. 换档判决块（451 点）与门限

| 项 | 旧 | 新（V4.2.0 `463fbd7`） |
|---|---|---|
| 校准累加块 | 16 点（0.71 ms） | **451 点 = 20.019 ms = 1 个 50 Hz 周期** |
| 计数器/累加和/右移 | 4 位 / 28 位 / ÷16 | 9 位 / 34 位 / ÷512 |
| 门限 `GAIN_SWITCH_TH` | 8,000,000 | **7,046,875** |
| 第一次判决 | 102 ms | **130 ms**（`DELAY_130MS`，第一个完整块 120.02 ms 才出） |

目的：消除市电相位对门限附近换档的影响。**门限与右移必须成对改，只改一边换档点偏 12%**。600 ms 正式采集起点、500 ms 第二次判决不变。

`r_delay_cnt` 32 bit @50 MHz 在 85.899 s 回绕：`ST_DCMEASURING` 的 `r_test_state==4'd4` 是优先分支会短路 DELAY 链，新流程 mode 3 仅 0.6 s、旧流程最多 20.4 s，**判为不致命**，仅在控制器中加注释。

### 8. Modbus 从站与寄存器

**帧格式（非标准）**：本机 **FC06 重载为多寄存器写**：`[从站][06][地址H][地址L][数量H][数量L][数据...][CRC]`，写 1 个寄存器 = **10 字节**（比标准多"数量"字段）。工程里**没有 FC10**（只有 0x03/0x06），帧里无 byte_count 字段。

写响应固定：`[从站][06][00 0C][00 01][结果码]`（1=成功 2=取值被拒），**不回显请求内容**。

**"数量"写 0 会被整帧丢弃、一个字节都不回**（固件按设计 abort）。

主要寄存器（以 `modbus_slave.h` 为准）：

| 地址 | 含义 | 备注 |
|---|---|---|
| 0x0003 | 目标温度 | |
| 0x0004/0x0005 | 高压电压/电流（加热板侧） | 单位 0.1V/0.1A |
| 0x0006 | 目标频率（协议写 R/W） | **远程排油未实现**（只存不动作） |
| 0x0009 | 温度 u16 / 0.1℃ | 协议表达不了负温，负值饱和到 0 |
| 0x000D | 放电时长 u16/秒，只写 | 测试参数区末，默认 60 s，一次性覆盖 |
| 0x0108 | 故障码 | 0x07 = 探针未插到位；0x08 = 采样停滞；**V6.2 才对齐 7 个取值**，≤V6.1 取值表错误 |
| 0x0200 / 0x0204 | 结果电容 / 结果 tanδ | 最终输出值 |
| 0x021E~0x022C | 校准实测区 | 全部反映该次测试最终显示值 |
| 0x0222 / 0x0224 | item=2 / item=3 实测回读 | mode=1 回读 CRM 值；mode=0/2 回旧法 |
| 0x022E | 本次拟合结果 | 不是"已校准标志" |
| 0x024A | 校准命令 | =2/3 时额外存扇区 8 |
| 0x024C / 0x024E / 0x0250 / 0x0252 | Cn / K / tan_K / tan_B（float） | CRM 直写系数 |
| 0x0256 | Cx 只读 | 实时 CRM 电容 |
| 0x025A | 加热板通讯口（0=RS485, 1=RS232） | 存 Flash item=9 |
| 0x025B | 算法模式（0=仅旧, 1=仅新, 2=双算法） | 存 Flash item=9；**>2 静默退回默认 2** |
| 0x025C | 加热前探针检测开关（1=启用默认/0=关闭） | 写后即时生效并存 Flash 扇区 9 |
| 0x025D | ρ 调试打印开关（R/W） | 存 Flash 扇区 9 |

**报警推送**：加热前探针检测失败时把 0x0108 置 0x07 并**主动推送一帧**；清 0 时**不推送**，只把寄存器自清 0（上位机需轮询 0x0108 才能撤报错）。

### 9. Flash 参数

- `flash_params_save_item(index)` 的 index 是**逻辑编号**，需经 `FLASH_ITEM_OFFSET(index)` 映射物理扇区。
- 已知映射：CRM 逻辑 item=6 → **物理扇区 8 @ 0x00FF6000**；电阻率 → 物理扇区 6 @ 0x00FFE000；系统配置 item=9 @ 0x00FF5000。
- `save_item` 每次保存都"整擦重写公共头扇区"（magic + item_valid 在内），擦除窗口 45~400 ms（W25Q128）⇒ 掉电/复位可能丢全部校准（静默回出厂默认）。将来方案：**同扇区双槽交替写**（magic+checksum+序号大者优先），不动 item 扇区格式。
- 结构体改大小但 `FLASH_PARAMS_VERSION` 未升 ⇒ 旧机升级后读出 0xFFFFFFFF = NaN；本次靠 `if (g > 0.0f)`（NaN 比较恒假）兜住。

### 10. 算法模式与校准入口（CRM）

- CRM 公式：`Cx = Cn × Re(Ix/In) × K`，`tanδ = -Im/Re`；`εr = Re_x/Re_0`（Cn 与 K 全相消，最稳）。
- **校准统一入口**：item=2（电容）/item=3（介损）一次测试同时记录旧法值与 CRM 值，`cal_mode_calculate` 分别算两套系数；上位机零改动。原 0x0254/0x0255/item=6/`complex_ratio_calibrate_K` 已删除。
- CRM 增量式 K：`K_new = K_old × (标准真值 / Cx_测量)`，范围 0.5~4.0。
- clear（清除系数）按 `ALGO_OLD_EN/NEW_EN` 门控，与 fit 侧对称；item 0/1/4/5 为共用项，不受门控。
- 三处耦合点必须协同维护：`CR_CH1_IM_SIGN=-1`、`channel_ratio_K=2.0`、相位**相加**。

### 11. 构建与固件识别

- PL：Vivado 2020.2 打开 `project_1.xpr` → 综合/实现/bitstream；PS：Vitis 2020.2 → `Oil_Loss` → `.elf` + `BOOT.bin`；加热板：Keil → `Project.hex`。
- **认版本不占串口**：`__attribute__((used)) const char g_fw_version[] = "Oil Dielectric Loss V" FW_VERSION " built " __DATE__ " " __TIME__;`（`used` 防被 `--gc-sections` 回收）→ `arm-none-eabi-strings Oil_Loss.elf | grep "Oil Dielectric Loss V"`。
- Vitis 删 `.metadata` 后报 `[Hsi 55-1594] Core axi_lite not found`：根因是**软件/驱动仓库注册丢失**，不是 IP 仓库；修复 = `xsct` → `repo -set {<axi_lite_1.0 路径>}`（含 drivers/ 那层）或 GUI Window→Preferences→Xilinx→Software Repositories。Vivado 2020.2 的 XSA **不嵌**自定义 IP 定义，属正常。

## 踩过的坑

- **CRM 电容只有标准值一半（50.9 vs 100.06 pF）** → Xilinx FFT IP 通道 2 输出 = **共轭(真值) ÷ 2**（幅值精确丢 1 bit：通道换算系数 128.00 vs 64.00；相位旋转 +0.8744°/帧 vs −0.8744°/帧） → 软件三件套补偿：`CR_CH1_IM_SIGN=-1`、`channel_ratio_K=2.0`、相位相加。判据：RMS 比值 2.0368 正常 ⇒ 模拟前端无恙，失配在数字通路。
- **"2 倍失配是硬件问题"的错误结底** → 只看了继电器配置与旧法标定，未看 FFT 逐帧原始值 → 加 `[CR-DBG]` 逐帧 4×104 个 FFT 原始值 + `tools/cr_fft_analysis.py` 才定性；诊断结论必须以实测数据为准。
- **长时间运行后 Modbus 请求全变异常帧、必须重启** → 3 ms 帧间隔超时被当成"帧完整" → 半截帧被解析、解析器锁到请求内部的 0x01 → 帧长改为按功能码+数量字段运行时算出（FC03=8，FC06=8+2N），空闲间隔只丢半截帧不判完整，CRC 校验前移，环形缓冲改 head/tail 单写者。
- **全哑、发啥都没响应** → 帧时钟打点 `last_byte_time` 设计成由 uart ISR 回调，`git checkout` 还原后漏贴 → 打点恒 0 → 空闲判定恒成立 → 收着的帧被当半截丢弃 → 打点改在 `modbus_slave_process()` 消费字节处，不依赖 uart.c 回调。
- **离线复现工具对"全哑"看不见** → `run()` 默认 `normal_iter_ms=1.0` 比一帧传输（≈0.7 ms）还慢，整帧总在同一次 process 收满 → 涉及时序的改动必须覆盖 0.1~0.3 ms 主循环周期。
- **开机加版本打印后 Modbus 异常** → `STDOUT_BASEADDRESS 0xE0000000 = UART0`，与上位机 Modbus 同一串口 → **固件里禁止无条件 `xil_printf`（含 banner）**，改用 `strings` 认版本。
- **便携版 Vitis 烧 QSPI 报 `Could not remove temporary file ...xicom_zynq_bin<pid>`** → 临时文件生成在 Vitis workspace 根目录，被 Eclipse 文件监视/杀软瞬时锁定 → 在 workspace 之外的独立 cwd 用命令行 `program_flash` 烧写即可成功。
- **绿色免安装烧写包启动后只打印一行 banner 就静默退出（rc=0）** → 缺 `data\parts` 器件库；但补齐后仍停在 "Initialization done" ⇒ Xilinx 烧写组件与安装级环境深度耦合，**选择性拷贝目录不可靠，生产机应安装完整 Vitis**。
- **ρ 平均"取 11 的倍数批"消工频的方案作废** → 前提"每批恰好 4096 点"不成立（每批丢 1~2 点），电网频率非精确 50 Hz → 改用正弦拟合（140 批信号 / 110 批零偏）。"11 倍数 / 44 批"已作废。
- **ρ 高阻档"乱飘"、正负极性结果不一致** → ① 测量支路非屏蔽线 50 Hz 耦合约 140 nA（200 G 信号仅 8 万码、干扰 ±4 万码）；② 介质吸收电流尾巴；③ 旧校准二次拟合取切线且每次在旧系数上累乘；④ 零偏符号只按应用极性判加减（等价默认零偏为正，零偏为负时误差 2×|零偏|）；⑤ 窗口非整周期 → 换屏蔽双绞线 + 60 s 加压 + `goff` 回归 + 正弦拟合 + `sig_sign`/`zero_pol` 有符号相减。
- **负极性全档平坦 −2.4%** → 负高压开环、实际值比设定值低约 2.4%（两个增益档一致 ⇒ 不在电流链路）→ 短期 K_neg 吸收，根治要硬件负压回采。
- **451 点判决块第二次测量误保持 475 档** → 校准使能关断时 `r_calib_cnt/r_calib_sum` 只冻结不清零，100~130 ms 只够一个块 → 块内 223/451 是旧点，均值 4.44e6 < 门限 7.05e6 → `f853a7b`（V4.2.1）：`!r_calib_en_d1` 时清零两路累加。16 点时代因一块只要 0.71 ms 从未暴露。
- **`SYS_CLK.xci` 写 10 MHz 而实际网表 5.76725 MHz** → 主 xci 没跟着 `SYS_CLK_1.xci` 更新 → `5e1a38e` 同步 31 个字段。**重生成该 IP 后必须核对 MULT_F=14.000 / CLKOUT0_DIVIDE_F=121.375**，否则 fs 变 39062.5 Hz、55 Hz 不再落 bin 10，整条测量链作废。
- **`PCM4202_TOP.v` 注释写 FIR latency 39** → 实际 `C_LATENCY = 29` → 只改注释，不动逻辑。
- **加热板电压/电流报大 10 倍** → `main.c` 写 `volt_mv/10`，但寄存器单位是 0.1V/0.1A ⇒ 应为 `mV/100`；影响 0x0004/0x0005/0x0008/0x0009。
- **多寄存器写"边校验边写"** → 块内第 k 个非法时前 k−1 个已生效，上位机只看到失败码 → 应"先全验后写"。
- **协议文档加表格行后 `os.replace` 偶发 `PermissionError [WinError 5]`** → 文件无 Word/WPS 进程也偶发（索引器/杀软瞬时占用）→ 重试一次即可。
- **PowerShell 重定向导出源文件后 Vivado 显示乱码、git 标记 binary** → PowerShell `>` 默认 UTF-16 LE（带 BOM）→ 用 UTF-8 无 BOM 重写或直接 `git checkout -- path` 恢复；同理 `uart.c` 是 **GBK**（`modbus_slave.c/.h` 是 UTF-8），直接编辑会损坏全文中文注释，必须按字节插入并保持 CRLF。
- **同一仓库并行开发（同事 Claude Code 分支）合并** → 直接 merge 易冲突 → `git ls-tree` 比文件清单 + 逐文件 `git show | diff --strip-trailing-cr` 找精确差异集，只搬差异文件，最后全树复核"只剩预期文件不同"；动 PL 文件先确认只改注释（`git diff -U0 | grep -v '^[+-][[:space:]]*//'` 为空）。
- **`flash_params_save_item(6)` 覆盖了电阻率扇区** → 把"逻辑 item 编号"当成"物理扇区号" → 改为 `save_item(8)`（CRM 扇区 @0x00FF6000）。
- **mode=1 下 0x0222 回读显示旁路值而结果寄存器正常** → `cal_auto_record(trimmed_mean_cap)` 传的是旧法值 → 改为 `cal_auto_record(*cup_capacitance)`。
- **mode=1 下旧法系数被误清除** → clear 侧无条件两套都清，而 fit 侧已按 `ALGO_OLD_EN/NEW_EN` 门控 → clear 加同样门控。
- **`modbus_slave.c` 报 `g_cr_enabled undeclared`** → 变量在 `sys.c` 定义，使用文件缺 `extern int g_cr_enabled;`。
- **BD 连线脚本"执行成功"但 SF 输入悬空、上板 104 帧全拒（CR 全 0）** → 脚本创建了外部端口但未 `connect_bd_net` → 必须验证 net 双端点，不能只看脚本无报错。
- **Vivado 综合报 368 个 IO 端口（器件仅 121）** → Vivado 内部生成 wrapper 时暴露全部 BD 接口端口（AXI/EMIO）覆盖手工 wrapper → 用 Create HDL Wrapper → **"Copy to new file"**（不让 Vivado 管理），保留 `ip_src_backup/wrapper/design_1_wrapper.v`（12.4 KB ≈ 69 端口；自动生成约 6.1 KB / 368 端口）。
- **0x025C 写入"啥回复也没有"** → 按标准 Modbus 给了 8 字节 FC06 帧，本机 FC06 需带"数量"字段（10 字节），数量=0 整帧丢弃 → 用 `01 06 02 5C 00 01 00 01 A6 28`。
- **无法判断板上固件新旧** → 读 0x025C 回两帧（`01 83 02 ..` 异常 + 值 FF FF）= 旧固件；单帧 = 新固件（双帧签名源于"一条请求发两帧"缺陷：register 函数自己发异常帧 return −1，process_* 忽略返回值继续拼正常帧）。
- **部分 PL 计算结果悬空**：`o_clip_alarm` 在 PL 算了但顶层无此端口 → 过量程完全不上报；`o_resistance_avg[23:0]` 无 AXI 读取路径；`w_fft_valid` 从未被读；`w_clk_locked` 从未引用。
- **UART RX 可能永久卡死** → ISR 一个中断只读 1 字节，GIC 配上升沿触发，FIFO 非空则中断线恒有效 → 积压 ≥2 字节后无新上升沿、链路死掉只能重启 → 修法：ISR 循环读空 + 使能 `XUARTPS_IXR_OVER` 并在溢出后复位 RX FIFO（**暂缓未修**）。

## 最终状态

- 主线版本 **V4.2.1**（`f853a7b`）；V4.2.0（`463fbd7` 换档判决块 + `5e1a38e` SYS_CLK 修正）与 V4.0.3（`4e7abac` ρ 平均、`373831a` 探针负温钳 0、`2bb554c`/`21dc501` 版本宏）均已合并。
- ρ 链路 2026-10-18 结案：合并并行分支 `0e49bc6` → `489e649`，只改 PS，**无需重烧 PL**；10M~200G 全合格。
- 生产烧录：`生产人员一键烧录包\` + `太乙一键烧录.exe`（FPGA/加热板/ESP32/MCU 四合一）；FPGA 下载器正点原子 PTD04，烧 FPGA 拨 **JTAG**、烧完拨回 **QSPI**。包内 FPGA bin 仍是 **V4.2.0**，需重编 V4.2.1 替换。
- 已知未完成/风险：升级到 V4.2.x 需**清 ρ 校准并重标**；MCU 侧补丁（0x025D 页面、0x0108=0x08 提示）未落地，只烧 PS 时这两个功能"哑"；BCK 域时序约束用户明确不补（`i_pcm4202_bck` 走非时钟专用脚，换 Vivado 版本/FPGA 批次时无工具兜底）；`DEBUG_PRINT_RHO_EN=1` 且 0x025D 默认开启时，每测一次 ρ 往 UART0（Modbus 口）吐约 108 个数字，靠 MCU 按 CRC 丢弃兜，建议出厂关闭。

## 来源

- raw/chat-archive/qoder/PROJECT-MEMORY.md
- raw/chat-archive/qoder/md/2026-10/2026-10-18_You are auditing a Xilinx Zynq-7020 Viva_agent-9dfe3170.md
- raw/chat-archive/qoder/md/2026-10/2026-10-26_你帮我看一下目前的 算法，然后呢 刚刚 我们_ef0c2180.md
- raw/chat-archive/qoder/md/2026-10/2026-10-15_你在帮我审查一个工业仪器的固件，目标是找_agent-b1ba8cae.md
- raw/chat-archive/qoder/KNOWLEDGE-INDEX.md
