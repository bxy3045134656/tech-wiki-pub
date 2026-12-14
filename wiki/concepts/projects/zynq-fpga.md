# ZYNQ 与 FPGA 开发实战

> 覆盖 Zynq-7000（7020 为主）PS/PL 协同开发的引脚与电平、AXI 总线与自定义 IP、中断与跨时钟域、外设驱动、程序固化与交付打包等实战要点与踩坑记录。

## 概述

Zynq-7000 系列（典型 Zynq-7020）是 ARM Cortex-A9 双核 PS + 可编程逻辑 PL 的异构平台。实战中的问题高度集中在几条主线：

- **引脚与电平**：MIO（0–53）固定映射、EMIO（54 起）经 PL 路由，电平由各自 VCCO bank 决定，1.8V/3.3V 不匹配是通信失败的高频根因。
- **PS↔PL 通信**：AXI-Lite 自定义 IP、AXI GPIO、IRQ_F2P 中断是三条最常用通路；地址映射、寄存器偏移、中断清除时序是主要坑点。
- **外设驱动**：IIC/单总线/SPI 类器件在 PS 软件时序下易受干扰，PL 硬件状态机在时序确定性上有结构性优势。
- **固化与交付**：BOOT.BIN 打包、QSPI 烧录、Vitis 工作区与自定义 IP 仓库恢复、源码包清理。

## 关键技术点

### 1. 引脚编号、EMIO 与电平

- **编号规则**：MIO 为 MIO0–MIO53；EMIO 从 54 起连续分配，`EMIO[n]` 对应系统引脚号 `54+n`。若 UART EMIO 先占用 EMIO54/55，则 GPIO EMIO 应从 EMIO56 开始，否则引脚冲突（GPIO 用 EMIO54 一直调不通即此因）。
- **GPIO Bank 划分（Zynq-7000）**：Bank0 = 0–31（MIO0–31），Bank1 = 32–53（MIO32–53），Bank2 = 54–85（EMIO0–31），Bank3 = 86–117（EMIO32–63）。Zynq UltraScale+ MPSoC 的 Bank 划分不同，EMIO 起始号需按对应 PinTable 确认。
- **EMIO 无固定物理引脚**：必须在 XDC 中用 `set_property PACKAGE_PIN` / `IOSTANDARD` 手动分配，否则 I/O Ports 窗口 Package Pin 列为空、EMIO 无响应。查看方式：搜 XDC 中 `gpio_emio`、`get_ports *emio*`、Synthesis→Open Synthesized Design→I/O Ports。
- **电平匹配**：MIO 电平由 VCCO_MIO0（MIO[0:15]）/VCCO_MIO1（MIO[16:53]）决定，多数开发板（ZC702/ZC706/ZedBoard）默认 1.8V；EMIO 经 PL 输出，电平由 PL bank VCCO（如 BANK13/34/35，常见 3.3V）决定。1.8V 高电平低于 3.3V 器件 Vih（约 0.7×VCC_IO ≈ 2.3V）会导致 I2C 逻辑 1 不被识别。
- **电源域不可混淆**：VCCO_1（Bank1，High Range）可配 1.8/2.5/3.3V，但 VCCAUX、VCCAUX_IO 必须 1.8V，VCCPINT 固定 1.0V。把 VCCAUX 误接 3.3V 可能永久损坏芯片。Vivado 中把 1.8V Bank 改成 3.3V 仅是软件配置，不能改变物理电压，会导致过流。
- **EMIO 双向连接**：顶层用 IOBUF，`tri_o` 接 I、`tri_i` 接 O、`tri_t` 接 T，端口声明 `inout`；用 `assign GPIO_0_0_tri_io = 1` 固定电平会失去 PS 软件控制能力。

### 2. PS GPIO 驱动（XGpioPs）

- 输出必须成对调用：`XGpioPs_SetDirectionPin(pin,1)` + `XGpioPs_SetOutputEnablePin(pin,1)`；只设方向不使能输出则引脚无输出。
- 切输入时先 `XGpioPs_SetOutputEnablePin(pin,0)` 再设方向为输入，否则内部输出驱动仍生效，读回恒为 1。
- `XGpioPs_WritePin` 对 PinNumber>15 使用 `XGPIOPS_DATA_MSW_OFFSET`，否则 LSW，通过掩码寄存器实现单 bit 写。
- `XGpioPs_CfgInitialize` 会把所有 Bank 中断禁用（INTDIS 写 0xFFFFFFFF）。
- 上下拉：`XGpioPs_SetPullPin` 配 `XGPIOPS_PULL_UP/PULL_DOWN/PULL_DISABLE`（旧版 SDK 可能未定义这些常量）。MIO 上下拉寄存器：MIO0-15 为 0xF8000700、MIO16-31 为 0xF8000704、MIO32-53 为 0xF8000708，每引脚 2 位（00 禁用/01 上拉/10 下拉/11 保留），需 `Xil_In32/Xil_Out32` 直接操作。
- PS GPIO 寄存器偏移：DATA_RO=0x000、DATA_WO=0x040、DIR=0x044、MASK_DATA_LSW=0x048、MASK_DATA_MSW=0x04C。SLCR 基址 0xF8000000，MIO 引脚配置寄存器起始偏移 0x07C，每引脚 4 字节（bit0-3 电平、bit4 上拉、bit5 下拉、bit7 施密特、bit9-10 驱动强度）。
- 悬空输入默认弱上拉，万用表（10MΩ）测得约 2.6V 而非 3.3V 属正常分压现象。

### 3. AXI-Lite 自定义 IP 与寄存器映射

- 地址解码：`ADDR_LSB=(C_S_AXI_DATA_WIDTH/32)+1`，32 位数据时为 2；`OPT_MEM_ADDR_BITS=3` 配合可寻址 16 个 32 位寄存器；`C_S_AXI_ADDR_WIDTH=6` 时地址空间 64 字节。
- 握手条件：`slv_reg_wren = axi_wready && S_AXI_WVALID && axi_awready && S_AXI_AWVALID`；`slv_reg_rden = axi_arready & S_AXI_ARVALID & ~axi_rvalid`。
- 典型寄存器布局（介损仪项目）：0x00 控制态、0x04 电阻增益+ch1 均值、0x08/0x14 电流高低字、0x0C 相位差、0x10 就绪位、0x18-0x24 FFT 实虚部、0x28 含 5 位 `sf_ch0/ch1`。
- **只读数据寄存器**应在时钟 always 块中每周期从锁存值更新（如 `slv_reg1 <= current_ch1_latched`），不能放在 `slv_reg_wren` 条件内；未用寄存器在 default 分支自赋值保持原值，避免综合出锁存器。
- 状态寄存器可用 `{30'b0, phase_data_ready, current_data_ready}` 编码就绪标志。
- 基地址对话框中的 `C_S00_AXI_BASEADDR=0xFFFFFFFF` 是占位符，实际地址以 Address Editor 为准（常见 0x43C00000、0x41200000）。偏移 = 索引×4，访问必须 4 字节对齐；访问 0xFFFFFFFF 等无效地址可能总线错误崩溃。
- 寄存器紧张时把 `C_S00_AXI_ADDR_WIDTH` 从 6 改 8 预留扩展；改地址宽度后需重新 Generate Output Products 和 Bitstream。

### 4. AXI GPIO

- 寄存器偏移：通道1 DATA=0x00、TRI=0x04；通道2 DATA=0x08、TRI=0x0C。**TRI 语义：1=输入，0=输出**（与直觉相反）。
- 常见基地址 0x41200000，地址范围 4KB（0x41200000–0x41200FFF）；Range=512 字节对应 High Address=Base+0x1FF。
- 驱动：`XGpio_SetDataDirection`（0=输出，0xFFFFFFFF=输入）、`XGpio_DiscreteWrite/DiscreteRead`；头文件用 `xgpio.h`（PL 端）而非 `xgpiops.h`（PS 端）。
- 32 位数据传输走芯片内部 AXI 总线，不占用 32 个外部物理引脚，仅时钟/复位/串口等少量引脚需约束。
- 方向寄存器应在初始化时设置一次，每次读取都重写会干扰配置。
- 直接寄存器访问：`*(volatile uint32_t*)(BASE+0x4)=0` 设输出，`*(volatile uint32_t*)(BASE)=0xFFFFFFFF` 输出高电平；标准函数为 `Xil_Out32`/`Xil_In32`（注意大小写，`xil_out32` 会 undefined reference），需 `#include "xil_io.h"`。

### 5. 中断（IRQ_F2P）与 GIC

- IRQ_F2P 为固定 16 位端口，必须整体使能；IRQ_F2P[0] 通常对应 GIC 中断号 61，[1] 对应 62（以 `xparameters.h` 中 `XPAR_FABRIC_*_INTR` 为准，不要硬编码）。
- 只连低位时 Vivado 会把 16 位总线折叠为 1 位；用 `xlconcat` 扩展为 16 位、其余接 0 最稳定。
- 初始化：`XScuGic_LookupConfig` → `CfgInitialize` → `Connect` → `SetPriorityTriggerType`（优先级 0xA0、触发类型 0x03 上升沿）→ `Enable`，并注册 `XIL_EXCEPTION_ID_INT` 异常处理。
- 中断处理：先读 `XSCUGIC_INT_ACK_OFFSET` 得 int_id，处理后写 `XSCUGIC_EOI_OFFSET` 发 EOI；**EOI 应写实际读到的 int_id 而非固定 ID**。
- **双重清除**：先清 PL 自定义标志，再清 GIC（GIC Distributor 基址 0xF8F01000，ICDICPR 偏移 `0x10C0+(IntId/32)*4`，写 1 清除）；清后加 dsb/isb 内存屏障。
- **中断 ID 1023（0x3FF）为伪中断**：PL 单周期脉冲（50MHz 下 20ns）远短于 CPU 响应延迟（>100ns），CPU 读 IAR 时中断已消失。解决：PL 改电平保持型（pending 标志保持到 PS 读数据后 ack 清除），或延长脉冲至 1us 量级；软件侧加 `if(int_id==1023) return;` 过滤且不置标志位。
- 两个中断处理函数都读共享 INT_ACK 会互相抢读导致丢中断；应统一入口读一次再分发。
- `XScuGic_IntrClear` 可能不在 BSP 库中（undefined reference），改用寄存器直写或 `XScuGic_SoftwareInterruptClear`。

### 6. 跨时钟域与数据交接

- PL 端 `o_phase_diff` 在 i_clk 域生成、AXI GPIO 在 PS FCLK 域读取，不同源会导致读到随机值（如 0xF72A4910）。单比特同步器、脉冲传输、格雷码同步器**不适用于 32 位任意总线数据**，应使用双寄存器同步或全握手总线同步器。
- 同步器复位可接 `peripheral_aresetn`（低有效，用作复位需取反）；直接引用不存在的 `proc_sys_reset` 信号会编译失败。
- FIR/FFT 的 `s_axis_data_tready` 可拉低（背压），RTL 把 FIR tready 接常量 1、FFT 悬空会静默丢样本，需握手或至少监测溢出标志。

### 7. 定点与算法约定

- **Fix32-29**：1 位符号 + 2 位整数 + 29 位小数，缩放因子 2^29（536870912.0f）。转换：`(int32_t)raw / (float)(1UL<<29)` 得弧度，再 `×180/π` 转角度。必须先转 `int32_t`，按无符号解释会出错。
- 修剪平均：100 样本排序后去两端各 10 个，取中间 80 个求均值（`TOTAL_SAMPLES=100, TRIM_COUNT=10, USED_SAMPLES=80`）。
- 介损：δ=90°−φ，`tan_delta` 由 δ(度)转弧度后 `tanf`；电容修正应乘 `sin(φ)` 或 `cos(δ)`，用 `cos(φ)` 在纯电容（φ=90°）时得 0 是错的。
- `xil_printf` 不支持 `%f`，需拆整数/小数用 `%d.%06d` 打印；用 `math.h` 需链接 `-lm`（否则 `undefined reference to tanf/pow`）。

### 8. 程序固化与 Flash

- BOOT.BIN 分区顺序：Zynq-