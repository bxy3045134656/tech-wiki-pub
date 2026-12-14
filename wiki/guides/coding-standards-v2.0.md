# Verilog-AI 硬件协同设计规范 V2.0

> 面向 AI 生成代码与工程师协作的统一硬件设计规范
> 覆盖：FPGA (Verilog/SystemVerilog) + MCU (C) + 前后端软件
> 基于 DeepSeek 硬件团队 V1.1 优化，补充工程实践

---

## 第1部分：FPGA 设计规范

### 1.1 信号命名（V2.0 优化）

| 前缀 | 含义 | 示例 | 优先级 |
|------|------|------|--------|
| `i_` | 输入端口 | `i_clk`, `i_rst`, `i_data` | **L0 强制** |
| `o_` | 输出端口 | `o_data`, `o_valid`, `o_done` | **L0 强制** |
| `r_` | 内部寄存器 | `r_cnt`, `r_state` | L1 推荐 |
| `w_` | 内部组合逻辑 | `w_enable`, `w_sel` | L1 推荐 |
| `P_` | 参数/状态 | `P_ST_IDLE`, `P_ST_ACTIVE` | L1 推荐 |

**V2.0 改进：**
- 移除冗余的 `ri_`/`ro_` 前缀，统一用 `i_`/`o_` + 描述性后缀
- 如需要区分"带寄存的输入/输出"，用 `i_data_reg` / `o_data_reg`
- 数组统一 `array` 后缀：`w_data_array[3:0]`

**例外：** AXI/AHB/standard 总线遵循各自命名规范（`s_axi_`/`m_axi_`）

### 1.2 复位规范

**统一使用同步高电平复位：**
```verilog
always @(posedge i_clk) begin
    if (i_rst) begin
        r_cnt <= 'd0;      // 统一用 'd0 初始化
        r_state <= P_ST_IDLE;
    end else begin
        r_cnt <= r_cnt + 1'b1;
    end
end
```

**关键规则：**
- ✅ 同步复位（避免异步复位恢复时间问题）
- ✅ 高电平有效（`i_rst`，不用 `i_rst_n` 除非有外部硬件约束）
- ✅ 所有寄存器必须有默认值
- ✅ 禁止使用 `initial` 块初始化（综合不支持）

### 1.3 接口设计规范（L0 强制）

**req/ack 握手协议（跨模块通信必用）：**
```verilog
// 主机侧
always @(posedge i_clk) begin
    if (i_rst) begin
        r_req <= 1'b0;
    end else if (o_ack && r_req) begin
        r_req <= 1'b0;      // 收到 ack 后释放 req
    end else if (i_start && !r_req) begin
        r_req <= 1'b1;      // 发起请求
    end
end
```

**关键规则：**
- ✅ 所有跨模块通信使用 req/ack 握手
- ✅ 数据总线与 valid 信号同步打拍
- ✅ 标准总线（AXI/APB）遵循官方规范
- ❌ 禁止组合逻辑跨模块直连

### 1.4 状态机设计（L1 推荐）

```verilog
// 三段式状态机
always @(posedge i_clk) begin
    if (i_rst) begin
        r_state <= P_ST_IDLE;
    end else begin
        r_state <= r_next_state;
    end
end

always @(*) begin
    r_next_state = r_state;  // default 防止锁存
    case (r_state)
        P_ST_IDLE:   if (i_start) r_next_state = P_ST_RUN;
        P_ST_RUN:    if (r_done)   r_next_state = P_ST_DONE;
        P_ST_DONE:                  r_next_state = P_ST_IDLE;
        default:                    r_next_state = P_ST_IDLE;
    endcase
end
```

### 1.5 跨时钟域处理（CDC）（L0 强制）

| 场景 | 方案 | 实现 |
|------|------|------|
| 单bit 慢信号 | 两级同步器 | `r_sync1 <= d; r_sync2 <= r_sync1;` |
| 单bit 快信号 | 脉冲同步器 | 边沿检测 + 握手 |
| 多bit 数据 | 异步 FIFO | `cdc_fifo.v` |
| 控制信号 | req/ack 握手 | 见 1.3 |

### 1.6 代码格式规范（L3 可选）

```verilog
// 模块定义
module my_module (
    input  wire        i_clk,
    input  wire        i_rst,
    input  wire        i_data,
    output reg         o_valid
);

// 信号声明（按位宽对齐）
reg  [7:0]  r_data    ;   // 数据寄存器
reg         r_valid   ;   // 有效标志
wire [31:0] w_addr    ;   // 地址总线

// 赋值语句（= 两侧空格）
assign o_data = r_data    ;  // 数据输出
assign o_valid = r_valid  ;  // 有效标志
```

---

## 第2部分：MCU 编程规范（STM32/C 语言）

### 2.1 文件组织

```
project/
├── Core/
│   ├── Inc/          # 头文件
│   │   ├── main.h
│   │   ├── gpio.h
│   │   └── uart.h
│   └── Src/          # 源文件
│       ├── main.c
│       ├── gpio.c
│       └── uart.c
├── Drivers/          # HAL/LL 库
└── Middlewares/      # 第三方库
```

### 2.2 命名规范

| 类型 | 规则 | 示例 |
|------|------|------|
| 全局变量 | `g_` 前缀 | `g_uart_handle` |
| 静态变量 | `s_` 前缀 | `s_rx_buffer` |
| 函数 | 小写+下划线 | `uart_send_data()` |
| 宏定义 | 全大写 | `MAX_BUFFER_SIZE` |
| 结构体 | `xxx_t` | `sensor_data_t` |
| 枚举 | `E_xxx` | `E_SensorState` |

### 2.3 中断处理规范

```c
// ✅ 正确：中断中只设标志，不处理逻辑
volatile uint8_t s_rx_flag = 0;

void USART1_IRQHandler(void) {
    if (__HAL_UART_GET_FLAG(&huart1, UART_FLAG_RXNE)) {
        s_rx_flag = 1;           // 只设标志
        __HAL_UART_CLEAR_FLAG(&huart1, UART_FLAG_RXNE);
    }
}

// 主循环中处理
void main_loop(void) {
    if (s_rx_flag) {
        s_rx_flag = 0;
        process_rx_data();       // 处理逻辑放这里
    }
}
```

### 2.4 关键规则

- ✅ 使用 HAL 库，保持可移植性
- ✅ 所有外设初始化后检查返回值
- ✅ 中断中禁止调用 printf/malloc
- ✅ volatile 修饰共享变量
- ✅ DMA 传输完成后检查传输错误

---

## 第3部分：前端开发规范（Vue/React）

### 3.1 项目结构

```
src/
├── components/     # 可复用组件
│   ├── Button/
│   │   ├── Button.vue
│   │   └── Button.css
│   └── Layout/
├── views/          # 页面组件
├── stores/         # 状态管理
├── utils/          # 工具函数
├── api/            # API 请求
└── assets/         # 静态资源
```

### 3.2 组件命名

- PascalCase: `UserCard.vue`, `DataTable.jsx`
- 文件名与组件名一致
- 私有组件加 `_` 前缀: `_InternalHelper.vue`

### 3.3 关键规则

- ✅ props 必须定义类型和默认值
- ✅ 避免 v-if 和 v-for 同用
- ✅ API 请求统一封装在 `api/` 目录
- ✅ 错误边界处理所有 async 操作

---

## 第4部分：后端开发规范（Python/Node.js）

### 4.1 Python 规范

```python
# 函数命名：snake_case
def process_sensor_data(data: dict) -> dict:
    """处理传感器数据
    
    Args:
        data: 原始传感器数据
        
    Returns:
        处理后的数据字典
    """
    if not data:
        raise ValueError("Empty data")
    # ...
```

### 4.2 Node.js 规范

```javascript
// 错误处理中间件
app.use((err, req, res, next) => {
    console.error(`[ERROR] ${err.message}`, err.stack);
    res.status(500).json({
        code: -1,
        message: 'Internal server error'
    });
});
```

### 4.3 API 设计规范

| 方法 | 用途 | 示例 |
|------|------|------|
| GET | 查询资源 | `GET /api/sensors` |
| POST | 创建资源 | `POST /api/sensors` |
| PUT | 更新资源 | `PUT /api/sensors/:id` |
| DELETE | 删除资源 | `DELETE /api/sensors/:id` |

**响应格式统一：**
```json
{
    "code": 0,
    "message": "success",
    "data": { ... }
}
```

---

## 附录：规范等级说明

| 等级 | 含义 | AI 生成代码要求 |
|------|------|----------------|
| **L0 强制** | 不遵守会导致电路/软件错误 | 必须严格遵守 |
| **L1 推荐** | 最佳实践，提高可维护性 | 默认遵守，用户可确认修改 |
| **L2 优化** | 性能/资源优化建议 | 建议遵守，可跳过 |
| **L3 可选** | 代码风格，不影响功能 | 可选遵守 |

---

_文档版本：V2.0_
_创建日期：2026-04-21_
_基于 DeepSeek 硬件团队 V1.1 优化_
_维护者：鑫宇 + 诺诺 🦞_
