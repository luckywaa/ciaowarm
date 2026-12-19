import logging
from datetime import date as dt_date, timedelta
from zoneinfo import ZoneInfo

DOMAIN = "ciaowarm"
LOGGER = logging.getLogger(__package__)
REQUEST_URL_PREFIX = "https://api.iwarm.com"
CONF_PHONE = "phone"
CONF_KEY = "key"

# 统计接口按服务端（北京时间）判定当日/当年，本地时区非 UTC+8 时日期需对齐
CN_TZ = ZoneInfo("Asia/Shanghai")

# work_mode 与预设模式名称的对应关系（与官方 App 保持一致）
WORK_MODE_LABELS = {
    0: "离家",
    1: "居家",
    2: "睡眠",
}


class XiaowoApiError(Exception):
    """小沃云端接口返回错误。"""


class XiaowoDevice:
    def __init__(self, phone, token, gateway_id, thermostat_id, boiler_id):
        self.phone = phone
        self.token = token
        self.gateway_id = gateway_id
        self.thermostat_id = thermostat_id
        self.boiler_id = boiler_id


class XiaowoThermostat(XiaowoDevice):
    def __init__(self, phone, token, gateway_id, thermostat):
        self.phone = phone
        self.token = token
        self.gateway_id = gateway_id
        self.thermostat_id = thermostat.get('thermostat_id')
        self.boiler_id = 0
        self.work_mode = thermostat.get('work_mode')
        self.trg_temp = thermostat.get('trg_temp')
        self.room_temp = thermostat.get('room_temp')
        self.room_temp_correct = thermostat.get('room_temp_correct')
        self.trg_temp_home = thermostat.get('trg_temp_home')
        self.trg_temp_leave = thermostat.get('trg_temp_leave')
        self.trg_temp_sleep = thermostat.get('trg_temp_sleep')
        self.thermostat_online = thermostat.get('thermostat_online')
        self.thermostat_name = thermostat.get('thermostat_name')

    @property
    def online(self) -> bool:
        """设备是否在线."""
        return bool(self.thermostat_online)

    def update(self, thermostat):
        self.work_mode = thermostat.get('work_mode')
        self.trg_temp = thermostat.get('trg_temp')
        self.room_temp = thermostat.get('room_temp')
        self.room_temp_correct = thermostat.get('room_temp_correct')
        self.trg_temp_home = thermostat.get('trg_temp_home')
        self.trg_temp_leave = thermostat.get('trg_temp_leave')
        self.trg_temp_sleep = thermostat.get('trg_temp_sleep')
        self.thermostat_online = thermostat.get('thermostat_online')
        self.thermostat_name = thermostat.get('thermostat_name')


class XiaowoBoiler(XiaowoDevice):
    def __init__(self, phone, token, gateway_id, boiler):
        self.phone = phone
        self.token = token
        self.gateway_id = gateway_id
        self.thermostat_id = 0
        self.boiler_id = boiler.get('boiler_id')
        self.heating_trg_temp = boiler.get('heating_trg_temp')
        self.dhw_trg_temp = boiler.get('dhw_trg_temp')
        self.auto_ctrl = boiler.get('auto_ctrl')
        self.season_ctrl = boiler.get('season_ctrl')
        self.switch_ctrl = boiler.get('switch_ctrl')
        self.dhw_preheat_enable = boiler.get('dhw_preheat_enable')
        self.dhw_preheat_status = boiler.get('dhw_preheat_status')
        self.boiler_online = boiler.get('boiler_online')
        self.water_pressure_value = boiler.get('water_pressure_value')
        self.heating_water_temp = boiler.get('heating_water_temp')
        self.dhw_water_temp = boiler.get('dhw_water_temp')
        self.heating_return_water_temp = boiler.get('heating_return_water_temp')
        self.dhw_return_water_temp = boiler.get('dhw_return_water_temp')
        self.flame_status = boiler.get('flame_status')
        self.fault_code = boiler.get('fault_code')
        self.dhw_preheat_mode = boiler.get('dhw_preheat_mode')

    @property
    def online(self) -> bool:
        """设备是否在线."""
        return bool(self.boiler_online)

    def update(self, boiler):
        self.heating_trg_temp = boiler.get('heating_trg_temp')
        self.dhw_trg_temp = boiler.get('dhw_trg_temp')
        self.auto_ctrl = boiler.get('auto_ctrl')
        self.season_ctrl = boiler.get('season_ctrl')
        self.switch_ctrl = boiler.get('switch_ctrl')
        self.dhw_preheat_enable = boiler.get('dhw_preheat_enable')
        self.dhw_preheat_status = boiler.get('dhw_preheat_status')
        self.boiler_online = boiler.get('boiler_online')
        self.water_pressure_value = boiler.get('water_pressure_value')
        self.heating_water_temp = boiler.get('heating_water_temp')
        self.dhw_water_temp = boiler.get('dhw_water_temp')
        self.heating_return_water_temp = boiler.get('heating_return_water_temp')
        self.dhw_return_water_temp = boiler.get('dhw_return_water_temp')
        self.flame_status = boiler.get('flame_status')
        self.fault_code = boiler.get('fault_code')
        self.dhw_preheat_mode = boiler.get('dhw_preheat_mode')


class XiaowoExtBoiler(XiaowoDevice):
    def __init__(self, phone, token, gateway_id, ext_boiler):
        self.phone = phone
        self.token = token
        self.gateway_id = gateway_id
        self.thermostat_id = 0
        self.boiler_id = 0
        self.ch_setpoint = ext_boiler.get('ch_setpoint')
        self.dhw_setpoint = ext_boiler.get('dhw_setpoint')
        self.ext_auto_ctrl = ext_boiler.get('ext_auto_ctrl')
        self.ch_enable = ext_boiler.get('ch_enable')
        self.dhw_enable = ext_boiler.get('dhw_enable')
        self.ext_boiler_online = ext_boiler.get('ext_boiler_online')
        self.ch_water_temp = ext_boiler.get('ch_water_temp')
        self.dhw_water_temp = ext_boiler.get('dhw_water_temp')
        self.flame = ext_boiler.get('flame')
        self.error_code = ext_boiler.get('error_code')

    @property
    def online(self) -> bool:
        """设备是否在线."""
        return bool(self.ext_boiler_online)

    def update(self, ext_boiler):
        self.ch_setpoint = ext_boiler.get('ch_setpoint')
        self.dhw_setpoint = ext_boiler.get('dhw_setpoint')
        self.ext_auto_ctrl = ext_boiler.get('ext_auto_ctrl')
        self.ch_enable = ext_boiler.get('ch_enable')
        self.dhw_enable = ext_boiler.get('dhw_enable')
        self.ext_boiler_online = ext_boiler.get('ext_boiler_online')
        self.ch_water_temp = ext_boiler.get('ch_water_temp')
        self.dhw_water_temp = ext_boiler.get('dhw_water_temp')
        self.flame = ext_boiler.get('flame')
        self.error_code = ext_boiler.get('error_code')


# 壁挂炉用量统计维度：日/月接口路径、JSON 字段、单位与中文名
BOILER_STATS_METRICS = {
    "gas": {
        "field": "gas",
        "day_path": "/ciaowarm/hass/v1/boiler/day/gas",
        "month_path": "/ciaowarm/hass/v1/boiler/month/gas",
        "unit": "m³",
        "name": "耗气量",
        "precision": 2,
    },
    "electric": {
        "field": "electric",
        "day_path": "/ciaowarm/hass/v1/boiler/day/electric",
        "month_path": "/ciaowarm/hass/v1/boiler/month/electric",
        "unit": "kWh",
        "name": "耗电量",
        "precision": 2,
    },
    "dhw_water": {
        "field": "dhw_water",
        "day_path": "/ciaowarm/hass/v1/boiler/day/dhw/water",
        "month_path": "/ciaowarm/hass/v1/boiler/month/dhw/water",
        "unit": "L",
        "name": "卫浴水用量",
        "precision": 0,
    },
}


class XiaowoValve:
    """集分水器单路阀门：回水温度、步数（可换算开度）与关联温控器。"""

    def __init__(self, valve: dict):
        self.valve_id = valve.get('valve_id')
        self.valve_online = valve.get('valve_online')
        self.return_water_temp = valve.get('return_water_temp')
        self.crt_step = valve.get('crt_step')
        self.trg_step = valve.get('trg_step')
        self.expected_trg_step = valve.get('expected_trg_step')
        self.max_step = valve.get('max_step')
        self.th_id = valve.get('th_id')
        self.work_mode = valve.get('work_mode')
        self.fault_code = valve.get('fault_code')
        self.valve_net_id = valve.get('valve_net_id')
        self.thermostat_name: str | None = None

    @property
    def configured(self) -> bool:
        """回路是否已接线（云端对空槽位固定回 离线/0 步/-1 或 0 温控器）。"""
        return bool(self.valve_online) or bool(self.max_step) or (self.th_id or 0) > 0

    @property
    def online(self) -> bool:
        """阀门是否在线."""
        return bool(self.valve_online)

    @property
    def open_percent(self) -> float | None:
        """当前开度百分比（max_step 为 0 或缺少 crt_step 时无法计算）.

        注意：云端 crt_step 实为「关度」（步数越大阀越关），真实开度 = 100 − 步数占比，
        已由用户现场实测确认（2026-12-13 水力平衡调试），勿改回正向占比。
        """
        if not self.max_step or self.crt_step is None:
            return None
        # 钳位到 0–100：步数可能因标定略超总步数或为负，不应出现越界开度
        return round(max(0.0, min(100.0, 100 - self.crt_step / self.max_step * 100)), 1)

    def update(self, valve: dict):
        self.valve_online = valve.get('valve_online')
        self.return_water_temp = valve.get('return_water_temp')
        self.crt_step = valve.get('crt_step')
        self.trg_step = valve.get('trg_step')
        self.expected_trg_step = valve.get('expected_trg_step')
        self.max_step = valve.get('max_step')
        self.th_id = valve.get('th_id')
        self.work_mode = valve.get('work_mode')
        self.fault_code = valve.get('fault_code')
        self.valve_net_id = valve.get('valve_net_id')


class XiaowoManifold(XiaowoDevice):
    """集分水器：挂在网关下，包含多路阀门。"""

    def __init__(self, phone, token, gateway_id, manifold: dict):
        self.phone = phone
        self.token = token
        self.gateway_id = gateway_id
        self.thermostat_id = 0
        self.boiler_id = 0
        self.manifold_id = manifold.get('manifold_id')
        self.manifold_name = manifold.get('name')
        self.manifold_online = manifold.get('manifold_online')
        self.valves: dict[int, XiaowoValve] = {}
        for valve in manifold.get('valves') or []:
            self.valves[valve.get('valve_id')] = XiaowoValve(valve)

    @property
    def online(self) -> bool:
        """设备是否在线."""
        return bool(self.manifold_online)

    def update(self, manifold: dict):
        self.manifold_name = manifold.get('name')
        self.manifold_online = manifold.get('manifold_online')
        for valve in manifold.get('valves') or []:
            valve_id = valve.get('valve_id')
            if valve_id in self.valves:
                self.valves[valve_id].update(valve)
            else:
                self.valves[valve_id] = XiaowoValve(valve)


class XiaowoBoilerStats:
    """壁挂炉用量统计：各维度近 30 天按天列表与当年按月列表。"""

    def __init__(self):
        # 各维度: {"daily": [{date, value}...], "monthly": [{month, value}...], "date"/"year": 拉取口径}
        self.data: dict[str, dict] = {metric: {} for metric in BOILER_STATS_METRICS}

    def set_daily(self, metric: str, items: list, query_date: str):
        """更新某维度按天列表（接口省略零用量日期，补 0 对齐连续日期序列；保留已有 monthly 字段）。"""
        field = BOILER_STATS_METRICS[metric]["field"]
        by_date = {item['add_time']: item for item in (items or []) if item.get('add_time')}
        start = dt_date.fromisoformat(query_date) - timedelta(days=29)
        daily = []
        for offset in range(30):
            day = start + timedelta(days=offset)
            key = day.isoformat()
            item = by_date.get(key)
            val = item.get(field) if item else None
            record = {"date": key, "value": val if val is not None else 0}
            if item and item.get("energy") is not None:
                record["energy"] = item["energy"]
            daily.append(record)
        self.data[metric]["daily"] = daily
        self.data[metric]["date"] = query_date

    def set_monthly(self, metric: str, items: list, query_year: int, current_year: int, current_month: int):
        """更新某维度按月列表（接口省略零用量月份，补 0 对齐 1–当月；历史年份补齐 1–12 月）。"""
        field = BOILER_STATS_METRICS[metric]["field"]
        by_month = {item['add_time'][:7]: item for item in (items or []) if item.get('add_time')}
        last_month = 12 if query_year < current_year else current_month
        monthly = []
        for month in range(1, last_month + 1):
            key = f"{query_year:04d}-{month:02d}"
            item = by_month.get(key)
            val = item.get(field) if item else None
            record = {"month": key, "value": val if val is not None else 0}
            if item and item.get("energy") is not None:
                record["energy"] = item["energy"]
            monthly.append(record)
        self.data[metric]["monthly"] = monthly
        self.data[metric]["year"] = query_year

    @property
    def updated(self) -> bool:
        """是否至少成功拉取过一轮."""
        return any(entry.get("daily") or entry.get("monthly") for entry in self.data.values())

    def daily_value(self, metric: str, offset_days: int = 0) -> float | None:
        """按天取值：offset_days=0 为当日（口径为拉取当日），1 为前一日，依此类推。"""
        daily = self.data[metric].get("daily") or []
        index = len(daily) - 1 - offset_days
        if index < 0:
            return None
        return daily[index].get("value")

    def current_month_value(self, metric: str) -> float | None:
        """当月累计值（月接口口径，约滞后一天）."""
        monthly = self.data[metric].get("monthly") or []
        if not monthly:
            return None
        return monthly[-1].get("value")

    def year_total(self, metric: str) -> float | None:
        """当年累计值（各月之和）."""
        monthly = self.data[metric].get("monthly") or []
        if not monthly:
            return None
        return round(sum(entry.get("value") or 0 for entry in monthly), 3)

