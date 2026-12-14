---
title: ZYNQ 外设驱动（UART/AXI/EMIO/I2C/ADC/DMA）
category: concept
tags: [zynq, axi-lite, emio, interrupt, i2c, fpga]
created: 2026-12-02
origin: refined-from-chat
sources_count: 8
---
# ZYNQ 外设驱动（UART/AXI/EMIO/I2C/ADC/DMA）

## 适用场景（1-3句）
Zynq-7020（XC7Z020）PS+PL 裸机工程（Vivado/Vitis 2020.x）：PS 通过 AXI-Lite 读 PL 数据、PL 经 IRQ_F2P 中断通知 PS、PS 侧 MIO GPIO 模拟 I2C 读温度、UART 中断收发、程序固化到 QSPI。PS 端 MIO 排满时要靠 EMIO/PL 扩 IO。

## 核心结论
- **中断 ID = 1023（0x3FF）= GIC 伪中断**：多为 PL 脉冲太窄（20ns 级）导致 CPU 响应前已消失；不得用 1023 做 EOI，处理函数开头必须过滤。
- **PL→PS 中断须 PL 端锁存 + PS 端写清除寄存器双清**，只清 GIC 会一直重进；纯脉冲源应改为锁存-确认电平中断。
- **IRQ_F2P 只能整体使能 [15:0]**，Vivado 不允许配成 2 位；只连需要的位，多余位接常量 0，否则位宽报错。
- **必须调 `XScuGic_SetPriorityTriggerType(&gic, int_id, 0xA0, 0x03)`**（0x03 = 上升沿/高电平）；触发类型与 PL 信号不匹配是“中断根本不进”的首要原因。
- **中断注册顺序**：GIC 初始化 + Connect + Enable 全部完成后，最后统一注册异常处理；顺序反了第二个中断不响应。
- **AXI GPIO 寄存器**：DATA 0x00、TRI 0x04（1=输入，0=输出）、ch2 0x08/0x0C、GIER 0x011C、IP_ISR 0x0120、IP_IER 0x0128；未开 Dual Channel 时两通道合并，16 位数据在 DATA 低 16 位。
- **访问 PL 寄存器必须用 `volatile` + Xil_In32/Xil_Out32，且该地址在 MMU 中按 Device（不可缓存）配置**，否则读到脏数据或 Data Abort。
- **PS MIO GPIO 复位后默认弱上拉**：按键/开关悬空读回恒为 1；靠外部 10kΩ 下拉，或显式写 MIO_PULL_CTRL。
- **EMIO 引脚号从 54 起（Zynq-7000），MIO 0–53**：软件按 0..N 编号用 EMIO 会指向 MIO，是 EMIO 冲突的典型原因。
- **MIO 引脚功能互斥**：Vivado 里已配为 SDIO/I2C/UART 的 MIO，代码再当 GPIO 用必失败；要改 Vivado 或换脚。
- **`XIicPs` 轮询收发在总线断开时会在内部 `Xil_In32` 上死等**：I2C 必须做超时、失败跳过、周期重试。
- **固化**：BOOT.BIN 分区顺序 fsbl.elf → system.bit → app.elf，且只能有 1 个 bootloader 分区；烧 QSPI 前启动模式必须置 JTAG（MIO4=0、MIO5=0）。
- **JEDEC ID = 00 00 00 表 Flash 完全未被识别**（开关/供电/连线）；能读到 68 03 … 却烧不进则是 BSP 缺该型号 FSBL Flash 驱动。

## 详细说明

### 1. AXI-Lite 寄存器映射（PS 侧访问 PL）
- 基地址取 Vivado Address Editor（常见 0x4120_0000 AXI GPIO、0x43C0_0000 自定义 AXI-Lite，64KB 空间），**以 `xparameters.h` 的 `XPAR_xxx_BASEADDR` 为准，不要手抄地址**。
- 偏移：`0x00 slv_reg0 … 0x3C slv_reg15`（C_S00_AXI_ADDR_WIDTH=6，共 16 个 32 位寄存器）；要加寄存器就加地址位宽，不要硬挤。
- 本项目分配：`slv_reg0` 控制、`slv_reg1/2` 电流 CH1/CH2、`slv_reg3` 相位差、`slv_reg4` 状态（bit0 电流就绪 / bit1 相位就绪 / bit2 电阻就绪）、`slv_reg5` 中断使能。
- 48 位数据拆两个 32 位寄存器；只取高 24 位时要写明位序，别默默丢位。
- “读即清除”就绪标志应在 `S_AXI_RVALID` 阶段清，不能只在 `slv_reg_rden` 沿清，否则 PS 尚未取到数据标志已掉。

### 2. PL→PS 中断（IRQ_F2P）
- PL 侧推荐结构：`data_valid` 上升沿 → 置位 ready 寄存器 → 输出电平中断；PS 读数据或写 ack 寄存器清 ready → 中断撤销 → 再允许下一次触发。
- 若必须用脉冲：宽度至少 1µs 量级（667MHz 下 CPU 响应含上下文保存易超 100ns），并配边沿触发。
- PS 侧流程：LookupConfig/CfgInitialize → Connect → Enable → SetPriorityTriggerType(…, 0xA0, 0x03) → 最后一次性 `Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_INT, …)` + `Xil_ExceptionEnable()`。
- 中断号取 `xparameters.h` 中 `XPAR_FABRIC_xxx_INTERRUPT_INTR`；Zynq-7020 上 IRQ_F2P[0..15] 通常为 61..76（依配置）。
- Handler：读 `XSCUGIC_INT_ACK_OFFSET` → id==1023 直接 return（不写 EOI）→ 读 PL 状态寄存器处理 → 写 `XSCUGIC_EOI_OFFSET`。
- 全工程只初始化一次 GIC；串口、定时器模块通过参数共享同一 `XScuGic` 实例，重复 CfgInitialize 会让后注册的中断失效。
- 无 `XScuGic_IntrClear` 时，可写 Distributor ICPR：偏移 `0x10C0 + ((IntId>>5)<<2)`。

### 3. EMIO 与 MIO GPIO
- 使能路径：Vivado → ZYNQ7 IP → MIO Configuration → GPIO → EMIO GPIO (Width)。MIO 0–53，EMIO 从 54 起（Zynq-7000）。
- `XGpioPs_SetDirectionPin(&gpio, 54 + n, …)` 才是 EMIO 第 n 位；写 0..53 会操作 MIO。
- 双向用三态：`GPIO_I` 读回、`GPIO_O` 输出、`GPIO_T` 方向；EMIO 引出的 PL 引脚必须做 IO 约束（如 LVCMOS33）。
- MIO 输入悬空读 1：内部默认弱拉高，需外部电阻或写 MIO_PULL_CTRL；从输出切输入先 `SetOutputEnablePin(…, 0)`。

### 4. PS I2C 读温度（ADT7410）
- 地址 0x48（A0/A1 接地），SCL/SDA 必配 4.7kΩ 上拉到 3.3V；无外部上拉时代码无法可靠替代。
- 硬件 I2C：MIO 必须配为 I2C 功能。若改用 GPIO 模拟，**Vivado 里必须把 I2C0 置 Not Used**，否则 MIO 复用冲突读不到。
- GPIO 模拟：两位 EMIO/AXI GPIO，严格起始-地址-ACK-数据-停止时序，每步带超时计数。
- 防卡死：状态机 + 超时 + 失败保留上次有效值 + 100ms 重试；失败不清零显示。
- 解析：ADT7410 为 13 位补码，`temp = (int16_t)raw / 128.0`；16 位模式先 `(int16_t)raw >> 3` 再 /16。

### 5. UART（PS UART0/UART1）
- 接收中断用 `XUARTPS_IXR_RXOVR` 并 `XUartPs_SetFifoThreshold(&inst, 1)`；只用 `RXFULL` 会一直等到 FIFO 溢出。
- 清中断：读 ISR 后把读到的值写回。
- RS485：需要 DE/RE 方向脚、120Ω 终端、共地；Modbus 从机不能主动发起，上报用“主机轮询 + 状态寄存器”。
- 收到 0x3F/'?' 多为帧错误/校验不一致：确认 8N1、波特率一致，`XUartPs_SetDataFormat(&inst, &fmt)` 传结构体指针。

### 6. 跨时钟域（PS 反馈 AD ↔ PL 控制环）
- 推荐异步 FIFO（FIFO Generator，Independent Clocks），深度 32–64；PL 域 AD 与 PS 域 AD 各一个，PL 状态机取齐。
- `data_valid` 宽度 ≥ 2 个接收时钟周期，或双打拍同步；多 bit 数据用格雷码或“valid 无效时才变”约定。
- 不建议把 DAC 时钟经 EMIO 送给 PS 的 AD 做同步：PS 外设与 CPU 之间仍是异步，只是把问题挪了位置。
- DDR + AXI DMA/HP 口适合大数据量，但要处理 Cache 一致性（CPU 写后 clean、PL 读前 invalidate），55Hz 控制环不必用。

### 7. FIFO / FIR 读取时序
- 标准 FIFO：`rd_en` 有效后下一拍数据才有效；FWFT：`empty` 变低时 `dout` 已有效。
- FIFO Generator 实际深度 ≠ 设定值：需要 4096 点，Standard 模式设 4097、FWFT 模式设 4095。
- 最后一个数据读完后 `dout` 保持旧值，用 empty + 计数器判定有效个数。
- FIR 重开采集前拉低 `aresetn` ≥ 2 拍，并丢弃 Summary 页 Group Delay 个点，否则前几十点来自历史数据。

### 8. 固化与启动（QSPI/SD）
- BOOT.BIN：`fsbl.elf`（唯一 bootloader 分区）→ `system.bit` → `app.elf`。
- XSCT：`program_flash -f BOOT.BIN -offset 0 -flash_type qspi-x4-single -url tcp:localhost:3121`（型号与 QSPI 模式按板改）。
- 烧录时启动模式 = JTAG（MIO4=0, MIO5=0）；MIO4/MIO5 与 QSPI DQ2/DQ3 复用，底板不得同时驱动。
- Bank0 电压需与 Flash 一致（3.3V Flash 则 Bank0=3.3V）；QSPI 模式（Quad/Dual Parallel）与原理图一致。
- JEDEC 全 00：查启动开关、供电、CS/CLK/DQ 连线；能读到 68 03 00 仍烧不进：BSP 缺 W25Q128JV 的 FSBL Flash 驱动。
- SD 卡启动可作为排除软件问题的对照路径（BOOT.BIN 放根目录 + 改开关）。
- 报 “Only one bootloader partition is allowed”：检查是否把 app.elf 也标成 bootloader。

### 9. 非阻塞流程改造（裸机）
- 单一活动流程：一个 deadline 时间戳 + 状态变量；`delay_start(&dl, ms)` 在状态机里启动，主循环比较定时器 tick，到期后转到下一状态。
- 禁止在同一函数调用内“启动后立即判断是否到期”；必须记录“当前在等哪个延时”，下次调用再判。
- 多流程并行时每个流程独立时间戳，避免互相覆盖。
- 定时器中断处理第一行就清标志；与串口共用同一个已初始化的 GIC。

## 常见坑（现象 → 原因 → 解决）
1. 中断进不去或只进第一个 → GIC 被串口/定时器重复初始化、未设触发类型 → 单一 GIC 实例 + `XScuGic_SetPriorityTriggerType(..., 0x03)`。
2. 中断里读到 ID=1023 → PL 脉冲太短（20ns 级） → PL 改锁存-确认电平中断，脉冲 ≥1µs；PS 过滤 1023 且不写 EOI。
3. 中断只触发一次或一直重进 → 只清 GIC 没清 PL 锁存 → 处理末尾写 PL 清除寄存器。
4. 中断 0 触发时中断 1 也进 → 两个 handler 连同一 ID / PL 组合逻辑毛刺 / IRQ 引脚耦合 → 先强制拉低 IRQ1 验证硬件，再查 ID 与毛刺。
5. IRQ_F2P 位宽报错 → 只使能了 [0] → 使能整个 [15:0]，多余位接 0，用 Concat 汇总。
6. AXI GPIO 数据全 0/恒 1 → 通道号错、单通道模式两通道合并、TRI 极性反 → 直接访问 0x00/0x04，TRI=1 为输入。
7. 访问 0x4120_0000 触发 Data Abort → MMU 未按 Device 配置或 bitstream 未加载 → 配 Device 属性、确认 PL 已配置；先用 XGpio 库验证。
8. `undefined reference to XGpio_Initialize` → BSP 未启用 xgpio → BSP 勾选驱动，或改直写寄存器。
9. 自定义 AXI-Lite 编译失败/驱动不生成 → IP Packager File Groups 未配驱动模板 → 先用直接寄存器访问绕过，再补 MDD/TCL。
10. I2C 读 ADT7410 卡死 → MIO50/51 仍是 I2C 功能却用 GPIO 模拟，或总线断开时库函数死等 → Vivado 将 I2C0 设 Not Used，代码加超时重试。
11. MIO 按键恒读 1 → 内部默认弱上拉 + 悬空 → 外部 10kΩ 下拉或写 MIO_PULL_CTRL。
12. EMIO 编号用错 → 按 0..N 编号却写进了 MIO 区 → 从 54 起编号。
13. FIFO 读出“首个为 0、后续整体滞后一拍” → 标准 FIFO 读时序 → 开 FWFT 或 `rd_en` 提前一拍。
14. FFT 只拿到 4095 点 → FIFO 实际深度比配置少 1 → Standard 配 4097 / FWFT 配 4095。
15. FIR 重开采集前几个点错乱 → 流水线寄存器残留历史 → 复位 FIR/FIFO 并丢弃 Group Delay 个点。
16. 串口收到 0x3F 或发多 0xCC → 校验/帧格式不一致、FIFO 残留、串口助手编码 → 统一 8N1、发前清 FIFO 等发送完成、换助手对照。
17. 固化后上电不启动 → 启动模式开关未切、BOOT.BIN 分区顺序错 → 改开关并按 fsbl→bit→elf 重打包。
18. 固化报 JEDEC 00 00 00 / 未识别 → 未进 JTAG 模式或硬件/电压问题 → 开关置 JTAG，量 MIO4/5 电平与 Bank0 电压。
19. 继电器动作后系统卡死/总线异常 → MOS 直驱冲击电流 + 长漆包线飞线电感 → 加 RC/续流、换双绞线、软件加 1s 级等待。

## 来源
- deepseek/2025-12/2025-12-17_ZYNQ7 Processing System Interrupt Config_18d78a2e.md
- deepseek/2025-12/2025-12-17_Zynq7020中断触发问题排查_cbf3e8d8.md
- deepseek/2025-12/2025-12-24_Zynq7020中断数据接收问题分析与修复_9de2c0a3.md
- deepseek/2026-01/2026-01-16_AXI GPIO接收温度数据问题分析_d503e0e5.md
- deepseek/2026-01/2026-01-14_Zynq EMIO控制添加步骤详解_e014ed5c.md
- deepseek/2025-12/2025-12-04_Zynq PS端I2C通信调试与修复_303f2011.md
- deepseek/2025-12/2025-12-24_FIFO读取数据异常原因分析与解决方案_20702a6e.md
- deepseek/2025-12/2025-12-03_AC601工业核心板QSPI烧录问题排查_a7b6fc7d.md
