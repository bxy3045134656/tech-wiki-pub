---
title: 绝缘油介损加热板温控（GD32 加热逆变控制器）
category: project
project: Oil_Dielectric_Loss_warmup
tags: [嵌入式, GD32F103, 温控, 加热逆变, 预测式热模型, Modbus, Zynq, 绝缘油介损]
created: 2026-12-02
origin: refined-from-chat
sources_count: 18
---

# 绝缘油介损加热板温控（GD32 加热逆变控制器）

## 项目概述

绝缘油介损测试系统中"加热板"子板的固件，工程目录 `Oil_Dielectric_Loss_warmup`，MCU 为 GD32F103C8T6（Cortex-M3，72MHz）。功能：经半桥逆变 PWM 加热油杯，NTC/PT100 双路测温，通过 RS485 Modbus RTU 从站与 Zynq 主控通信，内置多级安全保护与温控算法。控温决策可由上位机（Zynq）主导，本板也实现了本地"预测式热模型"控温（非传统 PID）。

## 硬件与架构

| 项目 | 参数/型号 |
|---|---|
| MCU | GD32F103C8T6，Cortex-M3，72MHz（8MHz HXTAL × PLL9） |
| 工具链 | Keil MDK + ARMCC V5，C90 模式（变量必须声明在块首） |
| PWM 输出 | PA0 = TIMER1_CH0（上管），PA2 = TIMER1_CH2（下管），互补半桥 |
| PWM 频率 | 1kHz（PSC=71 → 1MHz 定时器时钟；中心对齐 period=499） |
| 死区 | 软件 CCR 偏移实现双向死区，约 20μs（设计目标） |
| RS485 | PA9=TX / PA10=RX，USART0，从站地址 0x01，115200 8N1 |
| NTC | PA5，ADC0_CH5，10K@25°C，B=3950，10k 上拉，3.3V 参考 |
| PT100 | PB1，ADC0_CH9（常量名 ADC_ADC2_CH），分段线性插值 |
| 继电器 | PB12（HEAT_SW） |
| 风扇 | FAN1=PB7（随油杯/常开），FAN2=PB14（加热时开） |
| LED / 按键 | PB8（低电平点亮）/ PA15 |
| 油杯在位检测 | PC13 → EXTI13（最高优先级安全项） |
| 排油按钮 / 排油阀 | PB10 → EXTI10 / PB3 |
| SWD | PA13/PA14（运行期释放 PB3/PB4/PA15，SWD 仍可用） |
| 电流采样 | 10mΩ 分流电阻 + 20 倍运放 |
| 高压分压 | 1200:1 |

电压/电流/温度采集：ADC0 7 通道扫描 + DMA0 循环搬运，16 点滑动平均滤波；控制周期 10ms，ADC 处理 50ms。

## 关键技术点

### 1. 控制算法演进：PI → 三段式（全速 / 预测刹车 / 积分维持）

早期版本使用纯 PI：

```
error = target - probe_temp
error <= 0            → duty = 0，积分清零，断继电器
error <  8°C          → integral += error*0.01（限幅 3%~15%）
duty = error*0.02 + integral（限幅 0~60%，变化率 ±1%/10ms）
```

后改为三段式（10ms 周期执行）：

| 阶段 | 条件 | 输出 |
|---|---|---|
| 0 到达/过温 | error ≤ 0 | duty=0，断 PWM/继电器，积分清零 |
| 1 全速加热 | error > 8°C | duty = 0.60（积分清零） |
| 2 预测刹车 | 1°C < error ≤ 8°C | 基础 PI（Kp=0.02，Ki 积分限 3%~15%）+ 预测修正 |
| 3 积分维持 | error ≤ 1°C | duty = integral（3%~15%，后建议上限提到 20%） |

限制：duty 上限 60%，每 10ms 变化率 ±1%（DUTY_STEP=0.01）。

### 2. 预测刹车：余热预判

```
rate       = ΔT / 0.01s（需一阶低通：rate = 0.8*rate + 0.2*raw）
lag_time   = 低温<50°C: 6s；中温50~70°C: 4s；高温>70°C: 2s
predict    = probe_temp + rate * lag_time
predict_error < -1.0°C → duty *= 0.5
predict_error < -0.3°C → duty *= 0.7
```

后续评审修正：单纯 `rate × lag` 过于乐观（刹停后速率会下降），应乘以"余热效率"：`efficiency = 1.0 - (probe_temp - 25)/100`，限幅 0.2~1.0，即高温段余热能推动的温升要打折。

### 3. 最终落地方案：预测式热模型（替代 PID）

核心物理量——热库存 `g_heat_energy`（抽象能量，非焦耳）：

```
每 10ms：g_heat_energy += duty * HEAT_ACCUM_FACTOR(0.0012)
         g_heat_energy *= HEAT_DISSIPATE_NORMAL(0.999987)   // 每周期保留 99.9987%
         若 probe_temp > 150°C：再 * HEAT_DISSIPATE_HIGH(0.995)
         限幅 g ∈ [0, 50]（HEAT_ENERGY_MAX）
```

稳态近似：恒定 duty 下热库存收敛到 `duty × 0.0012 / 0.000013 ≈ duty% × 92`（50% duty ≈ 46）。

温度预测：

```
predict_temp = probe_temp + rate * lag_time + g_heat_energy * K
```

动态 K 系数：

| 热库存 | K_base |
|---|---|
| ≥ 15 | 0.40 |
| 5 ~ 15 | 线性插值 |
| ≤ 5 | 1.20 |

再按探头温度打折：

| 探头温度 | 倍率 |
|---|---|
| < 60°C | 1.00 |
| 60 ~ 85°C | 0.80 |
| > 85°C | 0.65 |

即 高温段最保守（宁可超调不可不到）。

控制决策：

- `predict_temp ≥ target` → 提前断热，进入**滑行（coast）**，靠余热到达目标；
- 误差较远 → 固定功率加热 `FIXED_DUTY_POWER = 0.50`；
- `error ≤ 0` → 停机退出滑行；
- **停滞重试**：滑行中温升速率 ≈ 0 持续 20s，清零热库存、退出滑行、重新加热，K 逐级下调（×0.70 / ×0.50 / ×0.30），最多 3 次。

### 4. 温升速率估计（2 秒滑动窗口）

- 环形缓冲长度 200（200 × 10ms = 2s），每周期写当前温度，满后回卷；
- `_raw_rate = (temp_now - temp_2s_ago) / 2.0`（°C/s）；
- 一阶低通：`g_filtered_rate = 0.15 * _raw_rate + 0.85 * g_filtered_rate`；
- 速率计算与是否加热无关，全程运行；排油解锁时清空缓冲与滤波状态。
- 调试寄存器：速率 ×100（0x000D），热库存 ×100（0x000C），占空比 ×1000（0x000E）。

### 5. 半桥逆变 PWM 与双向死区

- 中心对齐模式（TIMER_COUNTER_CENTER_BOTH），计数先增后减；
- CH0 用 PWM0 模式（counter < CCR 为高），CH2 用 PWM1 模式（counter ≥ CCR 为高），天然互补；
- `ccr_base = round(period × duty)`，限制 `ccr_base ≤ period - deadtime_ticks`；
- `CCR_CH0 = ccr_base`，`CCR_CH2 = ccr_base + deadtime_ticks`；
- 结果：上升计数段 CH0 先关、CH2 延后开；下降计数段 CH2 先关、CH0 延后开——两个方向都有死区；
- 影子寄存器 + 自动重装载使能，减少更新毛刺；仅在 CCR 变化时写寄存器。

### 6. Modbus RTU 寄存器映射

保持寄存器（FC03/06/10），13 个：

| 地址 | 名称 | 说明 |
|---|---|---|
| 0x0000 | 使能控制 | 0=关，非0=允许加热（排油锁存期间丢弃；2026-10 新增 probe_seen 门禁） |
| 0x0001 | 目标温度×10 | 600 = 60.0°C，范围 0~1200 |
| 0x0002/03/04 | Kp/Ki/Kd ×100 | PID 参数（热模型已替代，未使用） |
| 0x0005 | 油杯检测 | 0=无，1=有（只读） |
| 0x0006 | 排油控制 | 0=停，非0=开始排油 |
| 0x0007 | 排油状态 | 只读 |
| 0x0008 | 可排油标志 | 只读 |
| 0x0009 | 探针温度×10 | 上位机（Zynq）下发；主板侧另有"线圈电压"同名读法，走 FC04 输入寄存器 0x0009，两个地址空间不冲突 |
| 0x000A | 运行状态 | 只读 |
| 0x000B | 故障状态字 | bit0 过温 / bit1 过压 / bit2 欠压 / bit3 过流 / bit4 无油杯 / bit5 加热超时 |

输入寄存器（FC04），只读：0x0000 NTC×10，0x0001 PT100×10，0x0002/0x0003 电压/电流原始 ADC，0x0004/0x0005 电压 0.1V / 电流 0.1A，0x0006/0x0007 供电/线圈电压原始 ADC，0x0008/0x0009 供电/线圈电压 0.1V，0x000A/0x000B ADC1/ADC2 原始值，0x000C 热库存×100，0x000D 速率×100，0x000E 占空比×1000。

调试串口格式（DEBUG_PRINTF=1，复用 USART0，注意与 Modbus 冲突）：
`毫秒,探头温度,目标温度,占空比×1000,热库存,温升速率,预测温度`

### 7. 安全保护

| 保护 | 阈值 | 动作 |
|---|---|---|
| 过温 | 探针 ≥ 120°C（硬保护）；线圈温度 ≥ 110°C | 关 PWM + 继电器，开 FAN2 |
| 油杯不在位 | PC13 检测 | 最高优先级，全关一切（含排油、清积分） |
| 过压 | ≥ 420V | 关 PWM + 继电器 |
| 欠压 | ≤ 10V（且 >0） | 关 PWM + 继电器 |
| 过流 | \|I\| ≥ 30A | 关 PWM + 继电器 |
| 加热超时 | 单次 1800s（30 分钟） | 停机并置 bit5 |
| 探针失联 | 3s 未收到 0x0009 写入 | 停机（2026-10 修复） |

加热与排油互斥：排油按钮按下 → 停热并锁存，需主控重新下发加热指令才恢复。

### 8. 主控（Zynq）侧交互

- 主板主循环上电起无条件每 100ms 以 FC06 写 0x0009（探针温度），远早于使能指令；
- 寄存器两侧对齐：HEAT_EN 0x0000 / 目标温度 0x0001 / 探针温度 0x0009 / 运行状态 0x000A；
- 探针故障由主板先拦：`g_probe_disconnected` 时报错 0x07「探针未插到位」并终止测试。

### 9. 工程约束

- C90：变量声明必须在块首；注释保持中文；只改 `User/` 下代码；
- 构建产物 `Output/Project.hex`、`.axf`，`keilkill.bat` 清产物。

## 踩过的坑

- 过温保护只靠硬件阈值 120°C：从 78°C 升 80°C 靠"到点断电+余热冲"会冲不上去（高温散热快），必须留 15~20% 维持功率 → 引入积分维持/热模型。
- 阶段 3 积分沿用阶段 2 的低值：从低温升上来时积分可能只有 3%，不足以维持 80°C → 进入阶段 3 时按当前温度给积分初值（>75°C≈0.12，>60°C≈0.08，>40°C≈0.05，其余 0.03），上限提到 20%。
- 10ms 直接差分算速率被噪声放大：0.1°C 抖动 = 10°C/s 假速率 → 必须一阶低通（0.8/0.2 或 2s 窗口 + 0.85/0.15）。
- 预测刹车假设"当前速率会持续整个 lag_time"过于乐观 → 乘余热效率系数（随温度升高递减）。
- 探针失联保护被 early-return 跳过：心跳正常分支提前 return，导致探针断线时保护不执行 → 把探针检测移出 if/else，每 1ms 无条件判（commit feca34c）。
- 从没写过探针温度就下发使能：`holding_regs[9]` 初值 0，控制回路拿 0°C 假温度全速加热 → 在 0x0000 写 1 的唯一入口加 `heater_probe_seen()` 门禁（commit 2cabfa2）；后果是"静默拒绝"——使能被丢弃且不回错误码，上板必须验证正常流程不受影响。
- 死区配置存在两份：`INVERTER_DEAD_TIME` 宏与代码内 `deadtime_ticks` 变量，实际以变量为准（有文档写 1μs、有文档写 20μs、50μs，需以代码实测为准「待核实」）——改死区必须改对地方。
- CCR_CH2 = CCR_CH0 + DT 可能越界：必须限幅 `ccr_base ≤ period - deadtime_ticks`，否则周期边界出现异常波形。
- 只在 duty 变化时才写 CCR：否则频繁写寄存器产生毛刺/抖动。
- `heater_protect_check()`（过压/过流/欠压）未从主循环调用：早期仅过温与无油杯生效，读取 0x000B 会误以为全部保护在线。
- 部分源码为 GBK 编码，编辑器整篇重编码会损坏中文 → 改后必须验证编码仍为 UTF-8 且 diff 行数吻合。
- 调试串口与 Modbus 共用 USART0（PA9/PA10）→ 开 DEBUG_PRINTF 会与 Modbus 冲突，需分时或关闭。
- 排油解锁后未清速率缓冲/积分 → 重新加热时速率与积分带历史值，误判刹车/维持 → 解锁时清环形缓冲、`g_ctrl_integral`、`g_prev_probe_temp`。
- 比较：串/并联等效电路不会让 tanδ 差 20%（同频 tanδ_s = tanδ_p），误差来自 55Hz→50Hz 的 1/f 外推方向（此项属介损测量侧，与温控无关，仅作区分）。

## 最终状态

- 加热板固件具备：预测式热模型控温（热库存 + 速率 + 动态 K + 滑行 + 停滞重试）、半桥 1kHz 互补 PWM 双向死区、NTC/PT100 双测温、Modbus RTU 从站、多级保护（过温/无油杯/加热超时/探针失联）。
- 2026-10-15 提交：feca34c（修复探针失联保护被绕过）、cdd6c6c（死代码清理）、2cabfa2（使能加 probe_seen 门禁，13 行纯新增）。
- 未完成/保留：`heater_protect_check()` 过压/过流/欠压尚未接入主循环；PID 模块与 0x0002~0x0004 寄存器未使用；probe_seen 门禁待上板验证。

## 来源

- raw/chat-archive/qoder/md/2026-09/2026-09-20_IMPORTANT You MUST respond in zh-CN . Yo_bc0d186f.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_ac6bd3e1.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_975f1f33.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_5061122c.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_10f940ed.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_5c92b9b7.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_16feadc8.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_da23493b.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_9e2c81ad.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_a50f5c2e.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_e2ec0105.md
- raw/chat-archive/qoder/md/2026-10/2026-10-15_看一下这个项目今天最近的 几个 git 提交 验_df434888.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_29c5f88e.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_4923ef9a.md
- raw/chat-archive/deepseek/2026-05/2026-05-08_加热算法逻辑分析_d8382dad.md
- raw/chat-archive/deepseek/2026-04/2026-04-28_油介损停止和读取温度指令_728740c3.md
- raw/chat-archive/deepseek/2026-04/2026-04-17_解析绝缘油介损通信协议_ab58e453.md
- raw/chat-archive/qoder/md/2026-09/2026-09-20_The following is the core objective of t_5ed0fda4.md
