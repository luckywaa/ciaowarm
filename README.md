### 中文说明

1. 小沃目前支持接入Home Assistant的产品有：

    - 小沃精灵
    - 小沃精灵S1
    - 星联网关
    - 小融网关
    - 小沃壁挂炉
    - 小沃房间温控器
    - 集分水器（含各回路阀门）
    - 星联网关已完成适配的第三方壁挂炉


2. 接入步骤：

    - 通过应用市场下载并安装小沃云家App（Android和iOS都可以），通过手机号完成登录与绑定设备操作。
    - 点击此链接 ([获取授权码](https://cloud.iwarm.com/halogin.html))，通过手机号（注：输入的手机号需与步骤1的登录手机号一致）获取授权码，保存获取到的授权码。
    - 在 HACS 中添加本仓库：打开 HACS → 右上角菜单「⋮」→「自定义仓库」，输入仓库地址 `https://github.com/luckywaa/ciaowarm`，类别选择「集成」，点击「添加」。
    - 在 HACS 的「集成」列表中找到 Ciaowarm，点击「安装」（需 Home Assistant 2025.12 及以上版本），安装完成后重启 Home Assistant。
    - 点击Home Assistant左侧导航栏“配置”，点击"设备与服务"，点击右下角的“添加集成”，选择“Ciaowarm”品牌，在上面的输入框内输入步骤1和2所用的手机号，在下面的输入框内输入步骤2获取到的授权码，点击“提交”，即可完成接入。


3. 支持的参数：

    温控器：

   |      参数名      | 操作权限 |
   | :--------------: | :------: |
   |      网关ID      |   只读   |
   |     温控器ID     |   只读   |
   |  温控器在线状态  |   只读   |
   |    温控器名称    |   只读   |
   |     室内温度     |   只读   |
   |  修正后室内温度  |   只读   |
   | 温控器控制（Climate 实体） | 可读写（目标温度按当前模式写入 5-35℃，仅支持整数；预设模式：离家/居家/睡眠） |
   | 各模式目标温度（Number 实体 ×3） | 可读写（离家/居家/睡眠各一个，5-35℃，仅支持整数，无需切换模式即可调节） |
   
   
   
    小沃壁挂炉：
   
   |         参数名         |                      操作权限                      |
   | :--------------------: | :------------------------------------------------: |
   |         网关ID         |                        只读                        |
   |        壁挂炉ID        |                        只读                        |
   |     壁挂炉在线状态     |                        只读                        |
   | 壁挂炉总开关（Switch 实体） | 可读写（开机/关机，整机开关含采暖） |
   | 地暖开关（Switch 实体） | 可读写（开=冬季，关=夏季） |
   |   采暖水目标温度（Number 实体）   | 可读写（30-60℃，仅支持整数；自动控制采暖水目标温度开启时禁止设置） |
   |   卫浴水目标温度（Number 实体）   | 可读写（30-60℃，仅支持整数） |
   | 自动控制采暖水目标温度 |                       可读写                       |
   |   卫浴水短时预热开关   |    可读写（仅在壁挂炉支持卫浴水预热功能时开放）    |
   |     采暖水出水温度     |                        只读                        |
   |     卫浴水出水温度     |                        只读                        |
   |     采暖水回水温度     |                        只读                        |
   |     卫浴水回水温度     |                        只读                        |
   |     卫浴水工作模式     |                        只读                        |
   |         故障码         |                        只读                        |
   |        火焰状态        |                        只读                        |
   |         水压值         |                        只读                        |
   |  今日耗气量 / 本月耗气量  | 只读（属性含近 30 天按天与当年按月统计列表，可接入 HA 能源面板） |
   |  今日耗电量 / 本月耗电量  | 只读（属性含近 30 天按天与当年按月统计列表，可接入 HA 能源面板） |
   | 今日卫浴水用量 / 本月卫浴水用量 | 只读（属性含近 30 天按天与当年按月统计列表，可接入 HA 能源面板） |


    集分水器：

   集分水器设备下挂载各已接线回路的独立阀门子设备（1号阀、2号阀…），阀门经集分水器关联到所属网关。

   |         参数名         |                      操作权限                      |
   | :--------------------: | :------------------------------------------------: |
   |         网关ID         |                        只读                        |
   |       集分水器ID       |                        只读                        |
   |     集分水器在线状态     |                        只读                        |
   |  各路阀回水温度/开度/在线状态/故障码/关联温控器（独立阀门子设备）  |                        只读                        |


    第三方壁挂炉：
   
   |     参数名     |               读写               |
   | :------------: | :------------------------------: |
   |     网关ID     |               只读               |
   |  网关在线状态  |               只读               |
   |    自动控制    |              可读写              |
   |    采暖允许    |              可读写              |
   |    卫浴允许    |              可读写              |
   | 采暖水目标温度 | 自动控制禁止时可读写；允许时只读 |
   | 卫浴水目标温度 |              可读写              |
   | 采暖水实际温度 |               只读               |
   | 卫浴水实际温度 |               只读               |
   |     故障码     |               只读               |

4. 统计查询服务：

   - 在「开发者工具 → 动作」中选择 `ciaowarm.get_boiler_daily_stats`（按天统计）或 `ciaowarm.get_boiler_monthly_stats`（按月统计），勾选「返回响应」即可获取与 App 统计列表一致的数据。
   - 按天统计参数：`metric` 统计维度（gas 耗气量 / electric 耗电量 / dhw_water 卫浴水用量）、`start_time` 起始日期、`end_time` 结束日期（不能超过当前日期）、`boiler_id` 壁挂炉ID（仅一台时可省略）。
   - 按月统计参数：`metric` 统计维度、`year` 查询年份（不能超过当前年份，缺省为当前年份）、`boiler_id` 壁挂炉ID（仅一台时可省略）。

---
### English instruction

1. Ciaowarm currently supports the following products for integration with Home Assistant:

   - Ciaowarm Smart
   - Ciaowarm Smart S1
   - Starlink Gateway
   - Halowarm Gateway
   - Ciaowarm Wall-mounted Boiler
   - Ciaowarm room thermostat
   - Manifold (with per-loop valves)
   - Third-party Wall-mounted Boilers compatible with Starlink Gateway

2. Integration Steps:

   - Download and install the Ciaowarm App from the App store (available for both Android and iOS). Log in and bind devices using your phone number.
   - Click on this link ([Get Authorization Code](https://cloud.iwarm.com/halogin.html) and obtain the authorization code by entering your phone number (Note: The phone number entered must match the one used for login in step 1). Save the obtained authorization code.
   - Add this repository to HACS: open HACS → the "⋮" menu in the top right corner → "Custom repositories", enter the repository URL `https://github.com/luckywaa/ciaowarm`, choose "Integration" as the category, and click "ADD".
   - Find Ciaowarm in the HACS "Integrations" list and click "Download" (requires Home Assistant 2025.12 or later), then restart Home Assistant.
   - Click on the "Configuration" tab on the left sidebar of Home Assistant, then click on "Devices & Services", and finally click on "Add Integration" in the bottom right corner. Select the "Ciaowarm" brand, enter the phone number used in steps 1 and 2 in the input box above, enter the authorization code obtained in step 2 in the input box below, click "Submit", and you will have completed the integration.

3. Supported Parameters:

   Thermostat:

   | Parameter Name                | Operation Permission |
   | ----------------------------- | -------------------- |
   | Gateway ID                    | Read-only            |
   | Thermostat ID                 | Read-only            |
   | Thermostat Online State       | Read-only            |
   | Thermostat Name               | Read-only            |
   | Indoor Temperature            | Read-only            |
   | Correct Indoor Temperature    | Read-only            |
   | Thermostat Control (Climate entity) | Read-write (target temperature 5-35℃, integers only, written per the active preset; presets: Away/Home/Sleep) |
   | Mode Target Temperatures (3 Number entities) | Read-write (one per Away/Home/Sleep, 5-35℃, integers only, adjustable without switching presets) |
   
   Ciaowarm Wall-mounted Boiler:
   
   | Parameter Name                                        | Operation Permission                                         |
   | ----------------------------------------------------- | ------------------------------------------------------------ |
   | Gateway ID                                            | Read-only                                                    |
   | Boiler ID                                             | Read-only                                                    |
   | Boiler Online State                                   | Read-only                                                    |
   | Boiler Master Switch (Switch entity)                  | Read-write (On/Off; controls the whole boiler including heating) |
   | Floor Heating Switch (Switch entity)                  | Read-write (On = Winter, Off = Summer)                        |
   | Heating Water Target Temperature (Number entity)      | Read-write (30-60℃, integers only; disabled while Automatic Control of Heating Water Target Temperature is on) |
   | Bathroom Water Target Temperature (Number entity)     | Read-write (30-60℃, integers only)                            |
   | Automatic Control of Heating Water Target Temperature | Read-write                                                    |
   | Bathroom Water Short-term Preheating Switch           | Read-write (Only available when the boiler supports bathroom water preheating) |
   | Heating Water Outlet Temperature                      | Read-only                                                    |
   | Bathroom Water Outlet Temperature                     | Read-only                                                    |
   | Heating Water Return Temperature                      | Read-only                                                    |
   | Bathroom Water Return Temperature                     | Read-only                                                    |
   | Bathroom Water Operation Mode                         | Read-only                                                    |
   | Fault Code                                            | Read-only                                                    |
   | Flame Status                                          | Read-only                                                    |
   | Water Pressure Value                                  | Read-only                                                    |
   | Today's / Monthly Gas Consumption                     | Read-only (attributes include 30-day daily and current-year monthly statistics; usable in the HA Energy Dashboard) |
   | Today's / Monthly Electricity Consumption             | Read-only (attributes include 30-day daily and current-year monthly statistics; usable in the HA Energy Dashboard) |
   | Today's / Monthly DHW Water Consumption               | Read-only (attributes include 30-day daily and current-year monthly statistics; usable in the HA Energy Dashboard) |

   Manifold:

   Each wired loop gets its own valve sub-device (1号阀, 2号阀, …) under the manifold device, linked to its gateway through the manifold.

   | Parameter Name             | Operation Permission |
   | -------------------------- | -------------------- |
   | Gateway ID                 | Read-only            |
   | Manifold ID                | Read-only            |
   | Manifold Online State      | Read-only            |
   | Per-Loop Valve Return Water Temperature / Opening / Online State / Fault Code / Linked Thermostat (independent valve sub-devices) | Read-only |
   
   Third-party Wall-mounted Boiler:
   
   | Parameter Name                    | Operation Permission                                         |
   | --------------------------------- | ------------------------------------------------------------ |
   | Gateway ID                        | Read-only                                                    |
   | Gateway Online State              | Read-only                                                    |
   | Automatic Control                 | Read-write                                                   |
   | Heating Allowance                 | Read-write                                                   |
   | Bathroom Allowance                | Read-write                                                   |
   | Heating Water Target Temperature  | Read-write when Automatic Control is disabled; Read-only when enabled |
   | Bathroom Water Target Temperature | Read-write                                                   |
   | Heating Water Actual Temperature  | Read-only                                                    |
   | Bathroom Water Actual Temperature | Read-only                                                    |
   | Fault Code                        | Read-only                                                    |

4. Statistics Query Actions:

   - In "Developer Tools → Actions", select `ciaowarm.get_boiler_daily_stats` (daily statistics) or `ciaowarm.get_boiler_monthly_stats` (monthly statistics) with "Return response" enabled to fetch statistics lists matching the vendor app.
   - Daily statistics parameters: `metric` (gas / electric / dhw_water), `start_time`, `end_time` (YYYY-MM-DD, must not exceed the current date), `boiler_id` (optional when only one boiler exists).
   - Monthly statistics parameters: `metric`, `year` (must not exceed the current year; defaults to the current year), `boiler_id` (optional when only one boiler exists).