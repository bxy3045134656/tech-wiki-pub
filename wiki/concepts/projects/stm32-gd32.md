# STM32 与 GD32 单片机开发

> 覆盖 STM32F1/F3/F4/L4 与 GD32F103 的选型对比、串口/DMA 通信、定时器 PWM 与死区、Keil 构建排错、Modbus 固件架构及嵌入式 AI 部署的实战知识汇总。

## 概述

STM32 与 GD32 是国内嵌入式开发最常用的两条 MCU 主线。STM32 系列按内核与定位分层：F1（Cortex-M3，24–72MHz，90nm，低成本成熟生态）、F3（Cortex-M4F，72MHz，模拟外设强化）、F4（Cortex-M4F 高性能）、L4（Cortex-M4F，40nm 超低泄漏，超低功耗）。GD32F103 与 STM32F103 引脚基本兼容但**软件不完全兼容**：GD32 主频可达 108MHz，外设库 API 命名不同（`rcu_periph_clock_enable`、`gpio_init`、`timer_break_config`），定时器编号也不同（GD32 的 TIMER1 对应 STM32 的 TIM2）。

开发工具链以 Keil MDK + ARMCC V5（强制 C90）为主，工程采用源码级 vendoring（CMSIS + 标准外设库直接纳入仓库），无包管理器与 lockfile。典型应用包括串口 DMA 回显/环回、半桥逆变 PWM 加热控制、Modbus RTU 从站、矩阵键盘与 OLED HMI，以及基于 X-CUBE-AI 的 TinyML 部署。

## 关键技术点

### 1. 选型对比

| 维度 | STM32F103 | STM32F303 | STM32L4 |
|---|---|---|---|
| 内核 | Cortex-M3，72MHz | Cortex-M4F，72MHz（DMIPS/MHz 更高） | Cortex-M4F，80MHz |
| ADC | 2×12位 1Msps | 4×12位 5Msps，支持交错模式 | 12位 5Msps |
| 模拟外设 | 无 DAC/运放 | 2×12位 DAC、7 个超快速比较器（<30ns）、4 个可编程运放 | — |
| 特色 | 最大 512KB Flash/64KB RAM | HRTIM 皮秒级精度（数字电源/LLC） | Stop 2 <1µA、Standby 约 300nA、段码 LCD、AES、TRNG、双 Bank Flash |
| 工艺/电压 | 90nm，2.0–3.6V | — | 40nm，1.71–3.6V |

- **F303 与 F103 引脚兼容**，可在 F103 的 PCB 上直接替换，仅升级软件即可提升性能。
- 选型建议：成本敏感/大容量 Flash/维护老项目选 F103；FOC 电机控制、高速多路 ADC、内置 DAC/运放、HRTIM 数字电源、DSP 算法选 F303；超低功耗/电池长续航/LCD 驱动/硬件加密选 L4。

### 2. 串口与 DMA

- **通道映射（STM32F103）**：USART1_RX → DMA1_Channel5，USART1_TX → DMA1_Channel4；TX 用 `DMA_Mode_Normal`，RX 用 `DMA_Mode_Circular`。
- **引脚**：PA9 = TX（`GPIO_Mode_AF_PP` 复用推挽），PA10 = RX（`GPIO_Mode_IN_FLOATING` 浮空输入）。
- **已接收长度计算**：`RX_BUFFER_SIZE - DMA_GetCurrDataCounter(DMA1_Channel5)`。
- **DMA 重发前**：先 `DMA_Cmd(DISABLE)`，改 CMAR 与 `DMA_SetCurrDataCounter`，再 `ENABLE`。
- **标志检查**：必须用 `DMA1_FLAG_TC4` / `DMA1_IT_TC4` 等宏，不能把 CCR 寄存器位运算结果当参数传入。
- **1Mbps 波特率**：72MHz 下 `USARTDIV = 72,000,000/(16×1,000,000) = 4.5`，BRR = 0x4B。
- **硬件流控**：USART1 CTS=PA11/RTS=PA12；USART2 CTS=PA0/RTS=PA1；USART3 CTS=PB13/RTS=PB14。高波特率或处理不及时时用 RTS/CTS 防溢出。
- **DR 寄存器**：物理上是分开的 RX DR 与 TX DR，映射到同一地址，读访问 RX DR、写访问 TX DR；发送由 TXE 控制，接收由 RXNE 通知。
- **printf 重定向**：实现 `int fputc(int ch, FILE *f)` 调用 `USART1_SendByte`；`USART1_SendByte` 轮询 `USART_FLAG_TXE` 后 `USART_SendData`。
- **中断 vs 轮询**：中断事件驱动、响应微秒级、空闲可休眠，但高波特率频繁中断耗 CPU；轮询无上下文切换开销、背靠背连续流吞吐可能更高，但循环有耗时操作会丢数据。通用场景推荐中断。

### 3. 定时器 PWM 与死区

- **PWM 频率** = 定时器时钟 / `(PSC+1)/(ARR+1)`。例：72MHz、PSC=71、ARR=999 → 1kHz；20kHz 需 PSC=71、ARR=49。
- **GD32 TIMER1**：挂 APB1，APB1 分频不为 1 时定时器时钟自动倍频 2 倍（APB1=36MHz → TIMER1=72MHz）。默认通道 CH0=PA0、CH1=PA1、CH2=PA2、CH3=PA3；部分重映射 CH0→PA15、CH1→PB3；完全重映射 CH0→PA15、CH1→PB3、CH2→PB10、CH3→PB11。
- **硬件死区**：仅 TIMER0（高级定时器）支持 BDTR；TIMER1 为通用定时器，**无硬件死区**，软件互补需保证死区间隔。该版本 GD32 库无 `timer_deadtime_config()`，需用 `timer_break_struct_para_init()` + `timer_break_config()` 配置 CCHP 寄存器 DTCFG 字段。
- **软件互补**：`ccr_lower = ARR - ccr_upper - deadtime`，占空比接近 1 时可能上下管重叠，需限幅（如上限 0.98）。
- **死区原理**：一侧关断后延迟另一侧导通，使切换瞬间两管都关断；逻辑互补不能消除器件传播与关断延迟。
- **JTAG 引脚释放**：PA15/PB3/PB4 复位后默认是 JTAG 引脚，需 `GPIO_PinRemapConfig(GPIO_Remap_SWJ_JTAGDisable, ENABLE)` 或 `GPIO_SWJ_SWDPENABLE_REMAP`（保留 SWD）后才能当 GPIO 用。
- **AFIO 时钟**：GPIO 配为复用推挽后仍需使能 `RCU_AF`，否则复用不生效。

### 4. Keil / ARMCC V5 构建约束

- **C90 强制**：所有变量声明必须位于块作用域顶部，否则报 `#268 declaration may not appear after executable statement`；for 循环内声明 `uint32_t i` 报 `#254 type name is not allowed`。
- **inline 不支持**：ARMCC C89 模式默认不支持 `inline`，报 `identifier "inline" is undefined`，去掉即可。
- **宏定义**：STM32 标准库工程需定义 `STM32F10X_HD` 和 `USE_STDPERIPH_DRIVER`；GD32 大容量需 `GD32F10X_HD` 并配 `startup_gd32f10x_hd.s`。
- **函数名冲突**：自定义 `DMA_Init` 与库 `stm32f10x_dma.h` 冲突，重命名为 `DMA_Configuration`。
- **编译器版本缺失**：报 `uses ARM-Compiler V5.06 update 7 (build 960) which is not available`，在 Options for Target → Target 取消 Use default compiler version，改选本机已装版本。
- **Flash 算法缺失**：`No Algorithm found for: 08000000H - 080081B3H`，在 Debug → Settings → Flash Download → Programming Algorithm 手动 Add 覆盖该地址范围的 .FLM。
- **Pack 路径**：由 TOOLS.INI 的 RTEPATH 指定（如 `D:\software\KEIL5\PACK`），非默认 `ARM\PACK`；可用 PackUnzip.exe 命令行安装。
- **并发构建**：两个 UV4 实例并发构建会因 via 临时文件互删产生大量 `C3904U Could not open via file`，须单实例构建。

### 5. Modbus RTU 与固件架构（GD32 加热板）

- **通信**：USART0（PA9/PA10），115200 8N1，从站地址 0x01，支持 FC03/04/06/10；错误码 0x01 非法功能、0x02 非法地址、0x03 非法数据值、0x04 从站设备失败。
- **控制周期**：主循环 10ms，ADC 每 50ms 采样一次，16 点滑动平均滤波。
- **预测式热模型（非 PID）**：每 10ms `g_heat_energy += duty×0.0012`，按 `×0.999987` 衰减，上限 50；预测温度 = 当前温度 + 趋势×延迟 + 热库存×动态 K，K 在 1.20~0.40 间按温区（×1.0/0.8/0.65）插值。
- **保护阈值**：TEMP_MAX_LIMIT=120°C、VOLT_MAX_LIMIT_MV=420V、VOLT_MIN_LIMIT_MV=10V、CURR_MAX_LIMIT_MA=30A、DUTY_MAX=0.60；软保护 HEAT_TIME_LIMIT_S=1800s、HEAT_STALL_TIMEOUT_S=20s（停滞重试最多 3 次）。
- **故障体系**：`uint16_t` 位掩码 `g_protect.fault_code`，新增故障用 `(1<<n)` 宏；触发后立即 `heater_pwm_disable()` + `heater_relay_off()`，需 `heater_protect_clear()` 手动清除。故障寄存器 0x000B：bit0 过温、bit4 无油杯、bit5 加热超时。
- **异常处理**：NMI/HardFault/MemManage/BusFault/UsageFault 等 ISR 统一为空函数体 + `while(1)` 死循环，无恢复逻辑。
- **配置集中**：`heater_config.h` 是引脚、阈值、常量的唯一真源，其他模块不得硬编码 GPIO 号或寄存器地址。
- **调试输出**：`main.c` 中 `#define DEBUG_PRINTF 0` 控制，复用 Modbus 的 USART0，CSV 格式 `ms,pt,tg,dy,he,ra,pr`，每 100ms 一条；生产固件必须关闭，否则干扰 Modbus。

### 6. 嵌入式 AI 部署

- **工具链**：STM32Cube.AI（X-CUBE-AI）将模型转为 STM32 优化代码；Edge Impulse 提供端到端在线平台。
- **X-CUBE-AI 模板流程**：`ai_network_create → ai_network_init → ai_network_get_info → ai_network_run`。
- **API 版本差异**：uint8 常量名为 `AI_BUFFER_FORMAT_U8`（非 `AI_BUFFER_FORMAT_UINT8`）；该版本 `ai_buffer` 结构体无 `dims`/`n_dims` 成员。
- **printf 浮点**：newlib-nano 默认不支持，需勾选 "Use float with printf from newlib-nano" 或链接加 `-u _printf_float`。
- **TinyML 概念**：在毫瓦级功耗、几百 KB 内存的 MCU 上运行机器学习；YOLO 基于 CNN 适合端侧检测，Transformer 需轻量化（如 RT-DETR）才能落地。

## 具体案例与踩坑

### 串口 DMA 回显无现象
- **BufferSize=0**：DMA 发送通道 `DMA_BufferSize` 初始化为 0 导致发送无法启动，应设非零值并在使用时动态设置。
- **初始化顺序**：`main` 中先 `USART1_Init` 后 `SystemInit`，时钟未配好；应先 `SystemInit()`。
- **`DMA_GetCmdStatus` 不存在**：STM32 标准库只有 `DMA_GetFlagStatus`/`DMA_ClearFlag`，编译报 `Undefined symbol DMA_GetCmdStatus`，改用 `DMA_GetFlagStatus(DMA1_FLAG_TC4)`。
- **环形缓冲回绕**：`Echo_Data` 跨缓冲区尾部时仅保守截断，导致数据丢失，需分两次 DMA 传输。

### 大文件回显丢包（STM32F103RCT6）
- 轮询方式回显 10MB 文件丢包，原因：主循环检测延迟、收发速度不匹配、无流量控制。改为中断驱动（DMA HT/TC 中断）+ 环形缓冲区 + 限制单次传输长度。
- 10MB 缓冲对 64KB SRAM 不现实，需外