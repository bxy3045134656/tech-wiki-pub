---
title: 绝缘油介损与高压电源（DAC→DCDC→高压→ADC 全链路）
category: concept
tags: [绝缘油介损, 高压电源, PID控制, 标定, Zynq7020, 体积电阻率]
created: 2026-12-02
origin: refined-from-chat
sources_count: 13
---
# 绝缘油介损与高压电源（DAC→DCDC→高压→ADC 全链路）

## 适用场景（1-3句）
Zynq7020（PS+PL）平台上的绝缘油介损 / 体积电阻率测试仪：DAC8551 输出 0~5V → DCDC 升到约 500V 直流（交流支路用 PCM1792 + 变压器升到 2000V @55Hz）→ 标准电容/油杯 → ADC（ADS1115 或 PCM4202）→ FFT + CORDIC 求相位差 → tanδ。本页覆盖升压标定、PID 调压、相位精度、高阻测量、温控与干扰处理。

## 核心结论（要点列表，最前面，5-10 条，每条一句能直接用的判断）
1. **DAC→DCDC 是严格线性**：实测 V_HV = 101.955 × V_DAC + 0.3025（0.5V→51.28V … 4.5V→459.1V），R²≈1；代码必须保留 slope 和 offset 两个常数，不要只写"增益"。
2. **标定表方向必须是「目标 HV → DAC」**；如果表里存的是「实测 HV → 当时 DAC」，必须先反置再用，否则系统性差几伏（实测目标 500V 只出 494V）。
3. **高压 PID 放在 DAC 电压域**：先把 ADC 实测高压换成等效 DAC 值 (V_meas − OFFSET)/SLOPE，再与 target_dac 做 PID，输出天然落在 0~4.904V 限幅内。
4. **负高压不能把 PID 输出取反**：DAC8551 只出正压，负压由独立模块产生；测量值取绝对值进 DAC 域，符号只用于判稳与显示。
5. **495~504V 密集标定点必须保留**（4.91V→−495.2V、4.97V→−501.4V、5.00V→−504.2V）；DAC 钳位 5.0V 防过冲。
6. **"电压升到某个值就上不去"首选原因是 PID 参数太小**：误差 483V 时 Kp=0.002 只给 0.966V，积分又被限幅 0.1 压死 → Kp 提到 0.02 量级、先关 I/D。
7. **PL 出 DA、PS 做反馈**：50Hz 系统 PS 侧 PID 可接受（滞后数百 µs）；1kHz 以上必须把 PID 搬进 PL，PS 只下发幅值与系数。
8. **5MΩ 时相位误差变大（0.01° vs 50MΩ 的 0.002°）不是频谱泄漏**：DA/AD 同源且都是标准 55Hz，已经 MATLAB 验证；方向应转向信号链非线性（变压器饱和 / ADC 接近满量程 / 前端放大器）与通道串扰。
9. **相位批处理要等间隔采样、先换算角度再排序、再修剪平均**（去头尾各 10%，中间 80 个平均）；对原始定点值排序会让修剪平均完全失效。
10. **高阻（≥5G）误差是加性并联漏电而非比例误差**：用电导域 G_测 = K×G_真 + B 分极性×档位标定，单点乘系数必然修坏（实测 5G/10G 被抬飞 +7~12%）。

## 详细说明

### 1. 硬件数据链路（本项目）
| 环节 | 器件 / 接口 | 关键点 |
|---|---|---|
| 直流高压 | DAC8551（0~5V）→ DCDC → 0~−504V | 负高压由独立模块产生，DAC 本身只出正压 |
| 交流高压 | PCM1792（FPGA 驱动，PL 侧）→ 变压器 → 2000V @55Hz | 4096 点 55Hz 波形循环输出，主控 Zynq7020 |
| 测量 ADC | PCM4202（FPGA 驱动）→ FIR → FFT IP → CORDIC IP | 两路相角相减得 δ，再换算 tanδ |
| 反馈 ADC | ADS1115（I2C，PS 侧） | PGA：±6.144V=0x0000、±4.096V=0x0200、±2.048V=0x0400，超量程会损坏 |
| 高压回采 | 分压比 397.950 | 仅作闭环监测 |

ADS1115 电压换算：
~~~c
float lsb_size = full_scale_voltage / 32768.0f;
*voltage = raw_value * lsb_size * 397.950f;
~~~

### 2. 升压标定与插值（最终方案）
第一次标定的原始表（同一模块的物理真值）：
~~~
HV(V) :   0     -92.9  -195.8  -298.7  -401.6  -495.2  -501.4  -504.2
DAC(V):   0.0     1.0     2.0     3.0     4.0    4.91    4.97    5.00
~~~
- 低端斜率 ≈93 V/V，高端 ≈100 V/V → 必须分段线性插值；自变量是 HV 绝对值，因变量是 DAC。
- 目标 >504.2V 时钳位 DAC=5.0V；目标 <100V 存在极小非线性区，精密低压需补点。
- 全量程线性拟合：V_out = 101.955×V_in + 0.3025；另一版万用表实测校准 SLOPE=101.940、OFFSET=0.766（换线或换模块后 offset 变化明显，必须重标）。

修正版开环查表（C，实测一遍通过）：
~~~c
void hv_negative_openloop_fixed(u16 target_voltage)
{
    static const float hv_measured_table[] = {0.0f, -92.9f, -195.8f, -298.7f,
                                              -401.6f, -495.2f, -501.4f, -504.2f};
    static const float dac_setting_table[] = {0.0f, 1.0f, 2.0f, 3.0f,
                                               4.0f, 4.91f, 4.97f, 5.00f};
    float dac_voltage = 0.0f;
    float target_abs = (float)target_voltage;          // 负高压取绝对值
    if (target_voltage != 0) {
        for (int i = 0; i < 7; i++) {
            float cur = -hv_measured_table[i], nxt = -hv_measured_table[i + 1];
            if (target_abs <= nxt) {
                float t = (target_abs - cur) / (nxt - cur);
                dac_voltage = dac_setting_table[i]
                            + t * (dac_setting_table[i + 1] - dac_setting_table[i]);
                break;
            }
        }
    }
    if (dac_voltage > 5.0f) dac_voltage = 5.0f;
    if (dac_voltage < 0.0f) dac_voltage = 0.0f;
    dac8551_set_voltage_default(dac_voltage);
}
~~~

### 3. 高压闭环 PID（DAC 域，最终形态）
~~~c
const float DCDC_SLOPE  = 101.940f;
const float DCDC_OFFSET = 0.766f;

float target_dac = ((float)target_voltage - DCDC_OFFSET) / DCDC_SLOPE;
float max_hv     = 4.904f * DCDC_SLOPE + DCDC_OFFSET;   // 超限直接返回
pid_reset(&pid);
dac8551_set_voltage_default(0.0f);  delay_ms(1000);     // 从 0 起，等稳定

while (cycle--) {
    ads1115_read_voltage(0, &measured_voltage);          // 已是有符号值
    float measured_abs = fabsf(measured_voltage);
    float measured_dac = (measured_abs > DCDC_OFFSET)
                       ? (measured_abs - DCDC_OFFSET) / DCDC_SLOPE : 0.0f;
    float dac_output = pid_calculate(&pid, target_dac, measured_dac);
    dac8551_set_voltage_default(dac_output);             // 始终 0~5V，不加负号
    float tol = target_voltage * 0.0005f;                // 0.05% 判稳
    if (fabsf(measured_voltage) >= target_voltage - tol &&
        fabsf(measured_voltage) <= target_voltage + tol) stable_count++;
}
~~~
推荐参数起点：Kp=0.02、Ki=0.005、Kd=0.002、输出限幅 [0, 4.904]、积分限幅 2.0（DAC 域，单位 V）。

### 4. PID 参数过小 → "卡住"的定量判定
参数 Kp=0.002、Ki=0.0001、Kd=0.00005、积分限幅 0.1，误差 483V：
- P = 0.966V，I ≈ 1e−5V（第一次就被限幅到 0.1），D = 0.024V → 输出 ≈1.0V → 高压约 100V 后几乎不动。
- 修复顺序：Kp 放大 10~20 倍 → 关 I/D 验证能升到目标 → 加 I 消除稳态差 → 最后加 D 抑超调。
- 大误差段关积分（误差绝对值 >200V 时 Ki=0 或积分清零），中等误差增大比例增益，小误差恢复常规参数。
- 可选加输出变化率限制（每周期 ≤0.1V），防 DAC 突变冲击升压模块。

### 5. 交流高压（PL DA + PS AD）架构
- 方案 A（推荐）：PID 在 PL 用硬件乘法器实现；PS 每 ~100ms 采 AD 算 RMS/峰值/相位，只下发目标幅值与系数。
- 方案 B：PS 算 PID 回写 AXI 给 PL，环路滞后 ≥ 数百 µs；50Hz 尚可，1kHz 以上会震荡。
- 参考波形由 DDS/CORDIC 在 PL 生成，PS 只给频率与幅值。

### 6. 相位测量精度（0.001° 目标）
- PL：FFT(4096) 取基波 → CORDIC 求相角，Fix32-29（Q2.29，raw / 2^29 弧度），经 AXI GPIO（基址 0x41200000，DATA=0x0000，TRI=0x0004）送 PS。
- PS 批处理：固定间隔采 200 点 → double 转角度 → 按角度排序 → 去头尾各 20 → 中间均值；可叠加 3σ 剔除与一阶卡尔曼（Q=1e-4，R=1e-3）。
- 修剪平均建议 200 点去头尾各 10%~20%，用 double 累加；点数太少统计意义不足。
- 相位"噪声波形"成因排序：非等间隔采样 > 对原始定点值排序 > float 除法精度 > 频谱泄漏（本项目已排除）。

### 7. 高阻（≥5G）体积电阻率标定：电导域 K+B
- 校准前 raw 误差（对照标准电阻）：10M~1G 正 −0.16%~−0.61%；负极性全档平坦 −2.4%；100G 负 −12.03%，200G 正 −9.73% / 负 −10.40%。
- 电导域拟合 G_测 = K×G_真 + B：正极 K=0.995、B=+0.315 pS（≈并联 3.2 TΩ）；负极 K=1.019、B=+0.743 pS（≈1.35 TΩ）；开路测试独立复算 B=0.40/0.76 pS，两条路径吻合。
- 物理意义：1.3~3 TΩ 并联漏电（继电器、板面、线缆）相对 100G/200G 的 10/5 pS 信号电导抬高 4~15%，即"5G 以上测不准"主因。
- 实现要点：按极性 × 增益档分别存 K 与 bias；应用顺序"先减 bias 再乘 K"；拟合 fx=实测、fy=标准，合成 K_new=K_old/a、bias_new=bias_old−K_new×b（二次标定为 no-op）。
- 拟合门槛：≥3 点、G 跨度 ≥3 倍、a/K 在 [0.5,2]、|bias| ≤1 nS、NaN 自检。
- 标定点拉开（5G+100G 或 10G+200G），每点测 2~3 次取平均；电导域单点噪声可达 ±1~2 pS（5G 差 1% 就是 2 pS）。
- 负极性平坦 −2.4% 不是漏电，是负高压实际值偏低（开环），由 K_neg 吸收；根治需重标负极性 slope/offset 或硬件回采负压。

### 8. 测量流程与采样时序
- 零偏采集挪到加压前（继电器同状态、DAC=0，先采 10s）：得到与充电历史无关的真零点，同时省掉放电等待，单次测试 31s → 21s。
- 原"放电 10s 后采零偏"在 200G/400pF（τ≈80s）时远未放完，残留介质吸收电流使零偏 wander ±5k counts（200G 处 ≈ ±6%）。
- wait_for_stable_resistance（连续 3 次读数相同才采纳）多余：ready 中断 + 单次 32 位原子读足够，且会把"何时采纳"变成随机事件、放大不重复性。
- collect_rho_data 的 & 0xFFFFFF 丢掉 gain 位：批内混档时两档差 1000 倍，trim 12 个兜不住，应批内 gain 不一致即整批作废。
- tanδ 中 full_cup_capacitance = original_cap × cos_delta 是叠乘隐患，改为 trimmed_mean_cap × cos_delta。
- 口径：IEC 60247 要求油电阻率通电 60s 读数；本项目加压到采完约 13s，测真油会系统性偏低且随油种变化（标准电阻定标发现不了）。

### 9. 温控（加热）策略：大滞后系统
- 结构：有油杯才允许加热（否则强制停一切）；探针温度 ≥130°C 强制停机（FAULT_OVER_TEMP）；加热与排油互斥（加热优先）。
- 当前算法 = PI + 积分分离 + 防过冲：误差 >8°C 纯比例（上限约 60%），接近目标才积分（限幅 3%~15%），误差 ≤0 立即断输出并清积分，占空比变化率限 ±1%。
- 缺少 D 项不是缺陷：温度变化率有 3~10s 滞后，D 反馈的是"过去的斜率"；误差为 0 时余热仍在升温，D 会误刹车、加剧波动。
- 一阶模型标定：温度(t) = T0 + K×P×(1 − e^(−(t−τ)/T))；检测温度开始上升得 τ，取两点温度解 K、T，30~60s 完成，不必等稳态；K/T/τ 随温度变化，按 25/50/70°C 区间建参数库。
- 标定功率选 30~40% 较安全，不会过冲太多；死区阈值取 0.3°C 量级。

### 10. 干扰与安全（油杯 + 加热线圈）
- 回测线非双绞、屏蔽差 → 工频 pickup ±50~70k counts，换线后重复性明显改善，仍需重新摸底再标定。
- DS18B20 在油杯中跳变 / 单片机直接卡死 = 强交变磁场 + 单总线时序被破坏。措施按性价比排序：
  1. 3 线独立供电（禁用寄生供电）+ 引脚根部 0.1µF 陶瓷电容；
  2. VCC/GND/DQ 三线紧密绞合（绞距越密越好），远离加热线圈与粗电源线；
  3. 屏蔽网用短粗线单端接采集板数字地，传感器端悬空（两端接地形成地环路反而更差）；
  4. 三根线串铁氧体磁珠，探头外加铜箔并接数字地。
- 屏蔽网不接地 = 寄生天线 + 寄生电容，"昨天有用今天没用"依赖的是偶然寄生物理接地。
- 油杯从冰箱取出凝露时严禁上电：擦干 + 冷风吹电极/探针根部/接插件，确认干透并回温后再测，否则漏电短路/高压放电。
- 加热半桥 PWM 必须有死区（几十 ns~几 µs，IGBT 比 MOSFET 长）；GD32 高级定时器三步：TIMER_CCXN_ENABLE 互补使能 → timer_break_deadtime_config → timer_primary_output_config(TIMER1, ENABLE)；IRS21834S 可用外部 RDT 设死区（700V 浮动通道，4A 峰值驱动）。
- 死区使输出占空比线性平移：上管有效 = 理想 − 死区占比，下管 = 理想 + 死区占比，总和仍 100%；极小占空比会完全丢失，最大功率也达不到 100%。

### 11. 对外协议（Modbus RTU 从站，PS 端）
- 寄存器区段：0x0000-0x000B 测试参数（cup_capacitance float@0x0000、fill_times@0x0004、target_temp@0x0005、target_voltage[2]@0x0006、target_freq@0x0008、volume_voltage[2]@0x0009、volume_res_mode@0x000B）；0x0100-0x010B 控制/回读；0x0200-0x021B 结果（cup_capacitance、const1/2、loss1/2、resistivity1/2，各 float 占 2 个寄存器）。
- float 占 4 字节 = 2 寄存器，地址必须与结构体对齐；switch(addr) + memcpy 读写，非法地址返回 −1 / 异常码 0x01。
- CRC16-Modbus：初值 0xFFFF，多项式 0x8005（右移实现用反转值 0xA001），结果不取反，帧内低字节在前。帧 01 03 00 00 00 02 → 0xC40B → 发送 0B C4。
- 在线工具显示不同：勾了 REFIN/REFOUT 时会显示字节对调值（0xDDDB ↔ 0xDBDD），实际线上发送字节一致。

### 12. tanδ 精度定位（对外口径）
- 10 次重复：0.009446~0.009489（均值 ≈9.463e−3，标准差 ≈1.2e−5，CV ≈0.13%）；油杯电容 209.93~209.97pF（波动 <0.02%）。
- 重复性达实验室级；与保尔/麦格（Baur DTA 100C：±(0.5%读数+0.0001)，电容 ±0.05%；Megger OTS 100PB：±(1%读数+0.0001)，电容 ±0.1%）的差距在绝对精度标定，需标准油样/标准电容比对。
- 判据：10 次数据的标准差与变异系数即可评价重复性；绝对准确度必须靠标准器。

## 常见坑（现象 → 原因 → 解决）
- **目标 500V 只出 494V / 改完 504V** → 拿"HV→DAC"表当"Target→DAC"查，表方向反了；第二次矫枉过正 → 以 HV 为自变量插值得 DAC，保留 495~504V 密集点，钳位 5.0V。
- **高压升到约 100V 就上不去** → PID 参数太小且积分限幅被 0.1 压死 → Kp 提到 0.02 量级，先关 I/D。
- **负高压调试越调越乱** → 代码里 measured_voltage = 1 − measured_voltage 翻转，或给 PID 输出加负号（DAC 不支持负压）→ 删掉翻转，测量取绝对值进 DAC 域。
- **50MΩ 准、5MΩ 相位误差 5 倍** → 大信号触发变压器/前端非线性或通道串扰，而非频谱泄漏 → MATLAB 算 THD、看 ADC 码值分布、降激励高压对比、交换两路输入看误差是否随通道走。
- **示波器看到 55Hz 频率跳动** → 示波器与系统不同时钟造成，不是系统抖动 → 别误判为频谱泄漏去改 FFT。
- **修剪平均后相位仍是噪声波形** → "变化触发"采样 + 对原始定点值排序 → 固定间隔采样，先换算角度再排序，修剪平均 + 3σ。
- **5G 以上电阻测不准，单点系数越修越坏** → 加性并联漏电（B≈0.3~0.8 pS）而非比例误差 → 电导域 K+B、按极性×档分档拟合，标定点拉开并多次平均。
- **DS18B20 在油杯中跳变 / 主控卡死** → 加热线圈交变磁场 + 单总线窄脉冲时序被破坏 + 寄生供电 → 3 线独立供电 + 0.1µF、三线紧密绞合、屏蔽单端接数字地、磁珠。
- **屏蔽线"昨天有用今天没用"** → 屏蔽网未接地，靠偶然寄生通路 → 屏蔽网短粗线直连采集板数字地，传感器端悬空。
- **换油杯/换探针后屏蔽又失效** → 新硬件没形成寄生接地，纯天线 → 同一接地处理重做，并确认双绞。
- **GD32 中心对齐模式没波形** → 未调用 timer_primary_output_config 或未使能互补通道 → 互补使能 → 死区配置 → 主输出使能，三步齐全。
- **Modbus CRC 与在线工具对不上** → 工具勾了输入/输出反转，显示字节序不同 → 仍按低字节在前发送即可，或统一用 0xA001 右移实现。
- **新固件 + 旧 Flash 后高阻模型不生效** → 结构体 12→20 字节，bias 读成 NaN，NaN 自检静默回退旧逻辑且持久化 → 标定前清零（复位 bias=0），或 flash_params_init 后加 NaN/范围自检。
- **tanδ 结果偶发偏大** → original_cap × cos_delta 叠乘了两次 → 改为从 trimmed_mean_cap 计算。

## 来源
- deepseek/2026-04/2026-04-13_高压标定数据规律与代码分析_2f10d8f9.md
- deepseek/2025-12/2025-12-31_DA输出与升压电压线性关系拟合_dfc94585.md
- deepseek/2026-04/2026-04-12_负高压PID调节问题分析_6df6ff9e.md
- deepseek/2025-12/2025-12-21_电压调节系统PID控制实现_08eac46a.md
- deepseek/2026-01/2026-01-09_绝缘油介损测试相位误差分析_7b227d3b.md
- deepseek/2025-10/2025-10-28_绝缘油介损相位测量高精度算法探讨_a8143e59.md
- qoder/md/2026-10/2026-10-16_我的这个设备进行了这个校准测试，然后呢就_ca5d755c.md
- deepseek/2026-05/2026-05-06_温度传感器油杯跳变解决_84c88bbe.md
- deepseek/2026-04/2026-04-30_死区控制原理解释_b9bca3d4.md
- deepseek/2026-05/2026-05-08_加热算法逻辑分析_d8382dad.md
- deepseek/2025-12/2025-12-30_绝缘油介损测试数据精度分析与对比_61c0a573.md
- deepseek/2025-12/2025-12-02_Zynq PS端Modbus寄存器映射实现_92db828e.md
- deepseek/2025-12/2025-12-01_CRC16-Modbus校验算法实现_e21e3e1b.md
