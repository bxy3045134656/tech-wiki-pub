# 嘉立创与 PCB 设计

> 以嘉立创EDA（EasyEDA Pro）为核心工具链的 PCB 设计实践：API/Skill 自动化能力边界、原理图与 PCB 审查方法、电源与接口保护、高速布线与 EMC 要点，以及避雷器IED等真实工程的踩坑记录。

## 概述

本页汇总围绕嘉立创EDA展开的硬件设计实践，覆盖三条主线：

1. **工具链与自动化**：官方 `easyeda-api-skill`（操作编辑器中已打开的工程，经 Run API Gateway + WebSocket 桥接调用 `eda.*` 接口）与 `easyeda-eprj3-skill`（离线生成/编辑磁盘上的 `.eprj3` 工程，用 `design.json` 声明原理图与 PCB 几何并检查网表一致性）的定位互补；以及 bridge 端口、坐标单位、API 陷阱等实操细节。
2. **设计审查方法**：以 SurgeArresterIED（避雷器在线检测 IED）主板 + 五灯面板为样本，形成"位号/引脚/网络逐一比对 → 极性核查 → 电源与保护支路复核 → DRC/ERC 判读"的审查流程。
3. **电路设计知识**：防反接 PMOS、TVS/共模滤波、RS-485 隔离与偏置、以太网 PHY、ADC/DAC 选型与布线、HDMI/差分等长、内电层返修等。

工具能力边界的关键结论：嘉立创EDA API 主要覆盖项目管理、创建图纸、放置基础元件与简单连线，**PCB 端深度控制有限**（元件摆放、布线、铺铜效果差），官方未暴露完整自动布线引擎，核心算法与在线界面耦合、非为无头脚本设计。若要做 AI 自动画 PCB，应转向 KiCad + Python(pcbnew) + FreeRouting 等可完全脚本控制的平台，而非自研 EDA（最小可用版本也需数年，需原理图引擎、布局布线引擎、几何内核、铺铜算法、Gerber 输出）。

## 关键技术点

### 1. 嘉立创EDA API / Skill 运行机制

- **桥接**：Node.js bridge 端口范围 **49620-49629**，客户端自带 `run-api-gateway` 扩展自动连接，重载扩展后即连。HTTP 接口为 `GET /health`、`GET /eda-windows`、`POST /execute`。
- **执行上下文**：`async function(eda){...}`，必须 `await` Promise；iframe 中直接访问 `eda.xxx` 而非 `window.parent.eda`。
- **坐标单位**：PCB 为 1mil，原理图为 0.01inch（1 单位 = 10mil，A4 页 1170×825）。
- **层号**：1=Top / 2=Bottom / 15=Inner1。`pcb_Layer.getAllLayers()` 必返回 30 个 Inner + 200 个 Custom，只能看 `layerStatus` 判断实际层数。
- **网表导出**：`eda.sch_ManufactureData.getNetlistFile(fileName, ESYS_NetlistType)`，`.enet` 为 JSON 格式（components/pinInfoMap）；`sch_Netlist.getNetlist('EasyEDA')` 会永久 pending，不能当验证判据。
- **截图**：`eda.dmt_EditorControl.getCurrentRenderedAreaImage()` 返回 Blob，经 `FileReader.readAsDataURL` 转 base64；不要用 CopyFromScreen（会拍到用户隐私窗口）。
- **原理图信息**：方法名是 `getAllSchematicsInfo()`，不是 `getAllSchematicDocumentsInfo`；猜测 API 方法名会导致 HTTP 500，必须先查 references 文档确认签名。

### 2. 图元与属性操作要点

- **位号丝印**不是 string 图元：`pcb_PrimitiveAttribute.getAll()` 中 `key==='Designator'` 的条目给出 value/layer/rotation/mirror/x/y。
- **焊盘**：`pcb_PrimitivePad` 的 `rotation` 单位是**弧度**；`pad` 字段形如 `["RECT",sx,sy,0]` / `["ELLIPSE",d,d]` / `["OVAL",w,l]`，`hole` 为 `["ROUND",ø]`；`pad.primitiveId.slice(0,16)` 等于所属器件的 primitiveId，可据此把焊盘归到器件。
- **DRC 规则**：`pcb_Drc.saveRuleConfiguration(裸config, 配置名, true)` 三参数，第一参必须是裸 config（不能带 `{name,config}` 包裹），第三参 allowOverwrite 必须 true；**save 成功 ≠ 生效**，需再 `overwriteCurrentRuleConfiguration(getRuleConfiguration(名字).config)`。`pcb_Drc.check(strict, userInterface, true)` 第三参传 true 才返回详细违规数组。
- **LCSC 电阻料号是 EIA 编码**：4700=470Ω、4701=4.7k。

### 3. 电源入口保护链（避雷器IED 实例）

典型路径：`5V输入 → F1自恢复保险丝 → Q1(AO3401A)反接保护 → L1共模滤波 → 板内+5V → MP2315降压 + 两组隔离电源`。

- **AO3401A**（P沟道增强型 MOSFET，SOT-23，VDS=-30V，VGS=±12V，ID=-4A，VGS=-10V 时 RDS(on)≈50mΩ）：防反接接法为 D 接输入、S 接输出、G 下拉到地；正常上电经体二极管建立输出约 4.3V 后 VGS≈-4.3V 完全导通，反接时 VGS≈0V 截止。3.3V 系统驱动时 VGS 仅 -3.3V，导通电阻高于标称值，需确认发热。
- **栅极稳压管**：G-S 间并联 12V 稳压管（BZX84C12-Q / BZT585B12T-7 / SML4742A），**阴极接 S、阳极接 G**。SOT-23 封装 BZX84C12-Q 引脚 2 为阴极，引脚 1、3 为阳极（内部连通）。接反会导致正常工作时正向导通钳位约 0.7V，PMOS 无法关断且失去 VGS 过压保护。
- **TVS**：SMBJ5.0A（Vrwm=5V、600W@10/1000μs、最大钳位 9.2V、AEC-Q101），放在 PTC 之后、PMOS 之前到地，应对雷击浪涌与 EFT。
- **共模电感**：ACM7060-701-2PL-TL01（TDK，700Ω@100MHz、额定 4A、DCR 15mΩ、额定电压 80V、电感约 1.5μH、-40~+85℃），对 50MHz~800MHz 噪声抑制最佳；后级加 10~47µF 电解/钽 + 0.1µF MLCC 构成完整 LC 滤波。
- **PTC 位置**：应放在输入端 CN1 之后、PMOS 之前；放在 PMOS 输出侧时输出短路电流仍先流过 PMOS 沟道或体二极管。

### 4. RS-485 与隔离设计

- **TP8485E**（3PEAK，SOIC-8/MSOP-8）：供电 3~5.5V，最高 250kbps，1/8 单位负载，总线最多 256 节点，总线引脚 ±18kV HBM ESD；引脚 1 RO、2 /RE、3 DE、4 DI、5 GND、6 A、7 B、8 VCC。典型电路将 RE 与 DE 短接，由一个 IO 控制收发方向。
- **总线保护**：丝印 9V8C、两脚贴片、位于 485 收发器前端总线侧的器件判定为双向 TVS（如 GBLC08C 类，击穿约 9V）。
- **终端电阻**：最远端在 A、B 间并联 120Ω；**120Ω/0402 额定仅 62.5mW，持续差分 3V 时功耗 75mW 超额定**，需选 ≥0.5W 规格。
- **偏置电阻**：510Ω/0402 接在 PTC 外侧时，总线 B 对隔离地持续 +12V 时下拉电阻承受约 282mW，远超额定 62.5mW；改 510Ω/0805/0.5W 松下后 85°C 降额约 412mW，计入电阻 −5%、电源 5.5V、A 为 −7V 时约消耗 322mW。精度由 ±1% 变 ±5% 后，4.5V 双终端假设下远端偏置：0Ω 约 236mV、50Ω 约 194Ω、100Ω 约 164mV。
- **隔离**：两组隔离地 GND_ISO_G1/G2 保持独立不短接；隔离区内层铜边间距需按目标耐压和爬电要求核定，普通 6mil 间距 DRC 不能替代绝缘验证（实测主板区与两组隔离区内层铜边最小约 4.96mm，两组隔离区之间约 3.23mm）。
- **自动方向**：485 逐位自动方向在高电平位释放总线，可靠性依赖对端失效保护、偏置与线缆，建议改为整帧自动方向控制，并用实际线长、波特率、终端配置验证长线裕量。

### 5. 以太网 PHY 与高速布线

- **YT8531DH-CA**（裕太微）为 K112 IED 两路网口 PHY，数据手册列出 Sync-E（可从网线恢复时钟频率）；**PTP 硬件时间戳由 RK3568J 内部以太网控制器（stmmac）提供，而非 PHY**。启动镜像 Linux 6.1.141 已启用 `CONFIG_PTP_1588_CLOCK`、`CONFIG_STMMAC_ETH`、`CONFIG_DWMAC_ROCKCHIP`、`CONFIG_MOTORCOMM_PHY`，设备树两个网口节点均配置 PTP 参考时钟；上板可用 `ethtool -T eth0/eth1` 确认硬件收发时间戳能力。
- **等长**：以太网 RX 串联电阻两侧合并计算后，两组长度差约 3.66mm 和 5.62mm，现有等长分组未覆盖完整路径——**只算串联电阻之后路径会漏算**，需按全链路（含串阻前）复核时序预算。USB D+/D− 铜线总长差约 0.005mm，以太网 MDI 四对最大约 0.108mm。
- **HDMI**：差分对内部（TX0+ 与 TX0−）严格等长，误差 <5 mil（约 0.127mm）；对间误差 <10 mil（约 0.254mm）；差分阻抗 100Ω ±10%；对间间距 >15mil；换层过孔 ≤2 个并在换层处加回流地过孔；避免跨分割。
- **两层板风险**：GMAC0 到 PHY 直线跨度约 80mm 时阻抗与回流路径难控制，建议评估四层板与 PHY 位置。

### 6. 电源芯片与配置

- **MP2315**：采购料 MP2315SGJ-Z，库名仍为 MP2315GJ-Z；U3 的 AAM 脚用 64.9kΩ 接地（并 1nF），S 版手册推荐分压下臂最大 20kΩ，需按实际型号重算轻载配置。AAM 悬空属电源设计遗漏。
- **TPS63900DSKR**：四开关同步升降压，输入 1.8~5.5V、输出 1.8~5V 可编程、>400mA@3.3V、静态电流 75nA、WSON-10；外围需 2.2µH 电感（饱和电流 ≥1.5A）+ 22µF 输出 + VIN 就近 10µF，EP 多打过孔。CFG 配置：SEL=High 时 CFG1=36.5kΩ 对应 3.3V、CFG2=0Ω 对应无限流；SEL=Low 时 CFG3=16.2kΩ 对应 3.3V；EN 需 100k 下拉默认关断；**CFG/SEL 不可悬空**；输入限流应设无限档（100mA 档带不动全板）。
- **TPS3823/TPS3828**：TPS3823 为推挽输出，不能直接连 PMIC 开漏复位线（PMIC 拉低时输出争用）；改用开漏输出 TPS3828 可消除冲突。
- **MAX6369 看门狗**：SET=111 时启动延时和超时均 60~180 秒；10~30 秒对应同系列 MAX6373。需要电平翻转喂狗，单根线固定接高或接低不能喂狗。
- **RK809-5 上电时序**：LDO6 在 seq2、SWOUT1 在 seq4，PMUIO2 先于 VCC_3V3 上电，故 UART 上拉接核心板 VCC_3V3 不存在倒灌窗口。

### 7. ADC/DAC 选型与布线

- **Zynq-7020 采集**：多通道高精度优先 ADS8668（8 通道 16 位 SAR、SPI、片内基准与 MUX、±10V/±5V/0~10V 软件配置量程，通道分时复用非同步）；低速高精度选 ADS1115（4 通道 16 位 ΔΣ、I²C、