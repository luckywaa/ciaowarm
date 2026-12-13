"""Platform for sensor integration."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfPressure, UnitOfTemperature, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .base import XiaowoEntity
from .const import (
    DOMAIN,
    BOILER_STATS_METRICS,
    XiaowoThermostat, XiaowoBoiler, XiaowoExtBoiler,
    XiaowoManifold,
)

OPTIONS = {
    "thermostat_gateway_id": ["Thermostat_gateway_id", "网关ID", "mdi:identifier", None],
    "thermostat_id": ["Thermostat_thermostat_id", "温控器ID", "mdi:identifier", None],
    "room_temp": ["Thermostat_room_temp", "室内温度", "mdi:home-thermometer-outline", '°C'],
    "room_temp_correct": ["Thermostat_room_temp_correct", "修正后室内温度", "mdi:home-thermometer-outline", '°C'],
    "thermostat_online": ["Thermostat_online", "温控器在线状态", "mdi:signal-variant", None],
    "thermostat_name": ["Thermostat_thermostat_name", "温控器名称", "mdi:subtitles-outline", None],

    "boiler_gateway_id": ["Boiler_gateway_id", "网关ID", "mdi:identifier", None],
    "boiler_id": ["Boiler_boiler_id", "壁挂炉ID", "mdi:identifier", None],
    "boiler_online": ["Boiler_boiler_online", "壁挂炉在线状态", "mdi:signal-variant", None],
    "water_pressure_value": ["Boiler_water_pressure_value", "水压值", "mdi:speedometer", 'bar'],
    "heating_water_temp": ["Boiler_heating_water_temp", "采暖水出水温度", "mdi:sun-thermometer-outline", '°C'],
    "dhw_water_temp": ["Boiler_dhw_water_temp", "卫浴水出水温度", "mdi:water-thermometer-outline", '°C'],
    "heating_return_water_temp": ["Boiler_heating_return_water_temp", "采暖水回水温度", "mdi:sun-thermometer-outline", '°C'],
    "dhw_return_water_temp": ["Boiler_dhw_return_water_temp", "卫浴水回水温度", "mdi:water-thermometer-outline", '°C'],
    "flame_status": ["Boiler_flame_status", "火焰状态", "mdi:fire", None],
    "fault_code": ["Boiler_fault_code", "故障码", "mdi:alert-outline", None],
    "dhw_preheat_mode": ["Boiler_dhw_preheat_mode", "卫浴水工作模式", "mdi:alpha-m-box-outline", None],

    "ext_boiler_gateway_id": ["Ext_boiler_gateway_id", "网关ID", "mdi:identifier", None],
    "ext_boiler_online": ["Ext_boiler_online", "网关在线状态", "mdi:signal-variant", None],
    "ext_ch_water_temp": ["Ext_boiler_ch_water_temp", "采暖水实际温度", "mdi:sun-thermometer-outline", '°C'],
    "ext_dhw_water_temp": ["Ext_boiler_dhw_water_temp", "卫浴水实际温度", "mdi:water-thermometer-outline",
                           '°C'],
    "ext_flame": ["Ext_boiler_flame", "火焰状态", "mdi:fire", None],
    "ext_error_code": ["Ext_boiler_error_code", "故障码", "mdi:alert-outline", None],

    "manifold_gateway_id": ["Manifold_gateway_id", "网关ID", "mdi:identifier", None],
    "manifold_id": ["Manifold_manifold_id", "集分水器ID", "mdi:identifier", None],
    "manifold_online": ["Manifold_online", "集分水器在线状态", "mdi:signal-variant", None],
}


def _div10(value):
    """云端按 10 倍整数缩放的值转显示值（None 安全）。"""
    return value / 10 if value is not None else None


# 各测点从共享数据模型对象提取原始值
SENSOR_RAW = {
    "thermostat_gateway_id": lambda d: d.gateway_id,
    "thermostat_id": lambda d: d.thermostat_id,
    "room_temp": lambda d: _div10(d.room_temp),
    "room_temp_correct": lambda d: _div10(d.room_temp_correct),
    "thermostat_online": lambda d: d.thermostat_online,
    "thermostat_name": lambda d: d.thermostat_name,
    "boiler_gateway_id": lambda d: d.gateway_id,
    "boiler_id": lambda d: d.boiler_id,
    "boiler_online": lambda d: d.boiler_online,
    "water_pressure_value": lambda d: _div10(d.water_pressure_value),
    "heating_water_temp": lambda d: d.heating_water_temp,
    "dhw_water_temp": lambda d: d.dhw_water_temp,
    "heating_return_water_temp": lambda d: d.heating_return_water_temp,
    "dhw_return_water_temp": lambda d: d.dhw_return_water_temp,
    "flame_status": lambda d: d.flame_status,
    "fault_code": lambda d: d.fault_code,
    "dhw_preheat_mode": lambda d: d.dhw_preheat_mode,
    "ext_boiler_gateway_id": lambda d: d.gateway_id,
    "ext_boiler_online": lambda d: d.ext_boiler_online,
    "ext_ch_water_temp": lambda d: d.ch_water_temp,
    "ext_dhw_water_temp": lambda d: d.dhw_water_temp,
    "ext_flame": lambda d: d.flame,
    "ext_error_code": lambda d: d.error_code,
    "manifold_gateway_id": lambda d: d.gateway_id,
    "manifold_id": lambda d: d.manifold_id,
    "manifold_online": lambda d: d.manifold_online,
}

# 枚举类测点的原始值转中文展示；其余测点直接展示原始值
SENSOR_DISPLAY = {
    "thermostat_online": lambda raw: "在线" if raw else "离线",
    "boiler_online": lambda raw: "在线" if raw else "离线",
    # 注意：小沃壁挂炉云端 flame_status 语义为 真=无火（与第三方壁挂炉 ext_flame 的 1=有火 相反），
    # 此映射为厂商既有约定，勿"修复"
    "flame_status": lambda raw: "无火" if raw else "有火",
    "ext_boiler_online": lambda raw: "在线" if raw else "离线",
    "ext_flame": lambda raw: "有火" if raw == 1 else "无火",
    "manifold_online": lambda raw: "在线" if raw else "离线",
    "dhw_preheat_mode": lambda raw: {
        1: "短时预热",
        2: "定时预热",
        3: "水控单次预热",
    }.get(raw, "未启用"),
}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities):
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator = data["coordinator"]
    device_list = data["devices"]
    entities: list[SensorEntity] = []
    for device in device_list:
        if isinstance(device, XiaowoThermostat):
            device_id = "t" + str(device.thermostat_id)
            entities.append(XiaowoSensor(hass, coordinator, device, 'thermostat_gateway_id', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'thermostat_id', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'room_temp', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'room_temp_correct', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'thermostat_online', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'thermostat_name', device_id))
        if isinstance(device, XiaowoBoiler):
            device_id = "b" + str(device.boiler_id)
            entities.append(XiaowoSensor(hass, coordinator, device, 'boiler_gateway_id', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'boiler_id', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'boiler_online', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'water_pressure_value', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'heating_water_temp', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'dhw_water_temp', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'heating_return_water_temp', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'dhw_return_water_temp', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'flame_status', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'fault_code', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'dhw_preheat_mode', device_id))
        if isinstance(device, XiaowoExtBoiler):
            device_id = "e" + str(device.gateway_id)
            entities.append(XiaowoSensor(hass, coordinator, device, 'ext_boiler_gateway_id', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'ext_boiler_online', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'ext_ch_water_temp', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'ext_dhw_water_temp', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'ext_flame', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'ext_error_code', device_id))
        if isinstance(device, XiaowoManifold):
            device_id = "m" + str(device.manifold_id)
            entities.append(XiaowoSensor(hass, coordinator, device, 'manifold_gateway_id', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'manifold_id', device_id))
            entities.append(XiaowoSensor(hass, coordinator, device, 'manifold_online', device_id))
            # 仅已接线回路生成阀门传感器，挂在独立阀门子设备下（云端对空槽位固定回离线/0 步）
            for valve in sorted(device.valves.values(), key=lambda v: v.valve_id or 0):
                if valve.configured:
                    valve_device_id = f"v{device.manifold_id}_{valve.valve_id}"
                    for valve_type in ("return_water_temp", "open_percent", "online",
                                       "fault_code", "thermostat_name"):
                        entities.append(XiaowoValveSensor(hass, coordinator, device,
                                                          valve, valve_type, valve_device_id))

    # 壁挂炉用量统计传感器挂在统计协调器下（低频轮询，与实时设备轮询隔离）
    stats_coordinator = data.get("stats_coordinator")
    if stats_coordinator is not None:
        for device in device_list:
            if isinstance(device, XiaowoBoiler):
                device_id = "b" + str(device.boiler_id)
                for metric in BOILER_STATS_METRICS:
                    entities.append(XiaowoBoilerStatsSensor(
                        hass, stats_coordinator, device, metric, 'today', device_id))
                    entities.append(XiaowoBoilerStatsSensor(
                        hass, stats_coordinator, device, metric, 'month', device_id))

    async_add_entities(entities)


class XiaowoSensor(XiaowoEntity, SensorEntity):
    """定义一个温度传感器的类，继承自HomeAssistant的Entity类."""

    def __init__(self, hass, coordinator, device, option, device_id):
        """初始化."""
        super().__init__(hass, coordinator, device, device_id)
        self._object_id = OPTIONS[option][0]
        self._name = OPTIONS[option][1]
        self._icon = OPTIONS[option][2]
        self._type = option
        self._attr_unique_id = f"{super().unique_id}{OPTIONS[option][0]}"
        unit = OPTIONS[option][3]
        if unit == UnitOfTemperature.CELSIUS:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = unit
            self._attr_suggested_display_precision = 1
        elif unit == UnitOfPressure.BAR:
            self._attr_device_class = SensorDeviceClass.PRESSURE
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = unit
            self._attr_suggested_display_precision = 1
        if self._type in ("thermostat_online", "boiler_online", "ext_boiler_online",
                          "manifold_online"):
            self._attr_device_class = "enum"
            self._attr_options: list[str] = ['在线', '离线']
        elif self._type == "flame_status":
            self._attr_device_class = "enum"
            self._attr_options: list[str] = ['无火', '有火']
        elif self._type == "ext_flame":
            self._attr_device_class = "enum"
            self._attr_options: list[str] = ['有火', '无火']
        elif self._type == "dhw_preheat_mode":
            self._attr_device_class = "enum"
            self._attr_options: list[str] = ['未启用', '短时预热', '定时预热', '水控单次预热']

    @property
    def name(self):
        """返回实体的名字."""
        return self._name

    @property
    def unique_id(self) -> str | None:
        """Return a unique ID."""
        return self._attr_unique_id

    @property
    def icon(self):
        """返回icon属性."""
        return self._icon

    @property
    def extra_state_attributes(self):
        """Return entity specific state attributes."""
        return {"states": SENSOR_RAW[self._type](self._device)}

    @property
    def native_value(self):
        """返回当前的状态."""
        raw = SENSOR_RAW[self._type](self._device)
        display = SENSOR_DISPLAY.get(self._type)
        if display is not None:
            return display(raw)
        return raw


# 阀门测点：object_id 片段、名称片段、图标、单位
VALVE_OPTIONS = {
    "return_water_temp": ["return_water_temp", "回水温度", "mdi:water-thermometer-outline", '°C'],
    "open_percent": ["open_percent", "开度", "mdi:valve", '%'],
    "online": ["online", "在线状态", "mdi:signal-variant", None],
    "fault_code": ["fault_code", "故障码", "mdi:alert-outline", None],
    "thermostat_name": ["thermostat_name", "关联温控器", "mdi:subtitles-outline", None],
}


class XiaowoValveSensor(XiaowoEntity, SensorEntity):
    """集分水器单路阀门传感器：回水温度/开度/在线状态/故障码，属性携带步数与关联温控器。

    实体归属独立阀门子设备 v{manifold_id}_{valve_id}（经集分水器挂于网关）；
    has_entity_name 开启后友好名自动组合为「1号阀 回水温度」。
    """

    _attr_has_entity_name = True

    def __init__(self, hass, coordinator, manifold: XiaowoManifold, valve, option, device_id):
        """初始化."""
        super().__init__(hass, coordinator, manifold, device_id)
        self._valve = valve
        self._type = option
        object_id, name, icon, unit = VALVE_OPTIONS[option]
        self._name = name
        self._icon = icon
        # unique_id 与 beta.1 完全一致（xiaowo.m95Valve_3_open_percent），升级时实体自动迁移到阀门子设备
        self._attr_unique_id = f"xiaowo.m{manifold.manifold_id}Valve_{valve.valve_id}_{object_id}"
        if unit == UnitOfTemperature.CELSIUS:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = unit
            self._attr_suggested_display_precision = 1
        elif unit == '%':
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = unit
            self._attr_suggested_display_precision = 1
        if option == "online":
            self._attr_device_class = "enum"
            self._attr_options: list[str] = ['在线', '离线']

    @property
    def name(self):
        """返回实体的名字（has_entity_name 开启后前端组合为「1号阀 回水温度」）."""
        return self._name

    @property
    def unique_id(self) -> str | None:
        """Return a unique ID."""
        return self._attr_unique_id

    @property
    def icon(self):
        """返回icon属性."""
        return self._icon

    @property
    def device_info(self) -> DeviceInfo:
        """归属独立阀门子设备，经集分水器挂于网关."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            via_device=(DOMAIN, "m" + str(self._device.manifold_id)),
        )

    @property
    def extra_state_attributes(self):
        """返回步数明细与关联温控器 ID（关联温控器名称已单独作为传感器展示）."""
        valve = self._valve
        return {
            "crt_step": valve.crt_step,
            "trg_step": valve.trg_step,
            "expected_trg_step": valve.expected_trg_step,
            "max_step": valve.max_step,
            "work_mode": valve.work_mode,
            "valve_net_id": valve.valve_net_id,
            "th_id": valve.th_id,
        }

    @property
    def native_value(self):
        """返回当前状态；单阀离线时温度/开度回 None，避免误报 0 值."""
        valve = self._valve
        if self._type == "return_water_temp":
            return valve.return_water_temp if valve.online else None
        if self._type == "open_percent":
            return valve.open_percent if valve.online else None
        if self._type == "online":
            return "在线" if valve.online else "离线"
        if self._type == "fault_code":
            return valve.fault_code
        if self._type == "thermostat_name":
            return valve.thermostat_name
        return None


# 统计传感器维度设备类/单位映射（与 BOILER_STATS_METRICS 的单位一致）
STATS_DEVICE_CLASS = {
    "gas": (SensorDeviceClass.GAS, UnitOfVolume.CUBIC_METERS),
    "electric": (SensorDeviceClass.ENERGY, UnitOfEnergy.KILO_WATT_HOUR),
    "dhw_water": (SensorDeviceClass.WATER, UnitOfVolume.LITERS),
}

STATS_ICONS = {
    "gas": "mdi:meter-gas-outline",
    "electric": "mdi:lightning-bolt-outline",
    "dhw_water": "mdi:water-outline",
}


class XiaowoBoilerStatsSensor(CoordinatorEntity, SensorEntity):
    """壁挂炉用量统计传感器：今日/本月用量，属性携带日/月统计列表（可渲染统计图表）。

    统计数据来自云端独立接口，不受壁挂炉实时在线状态影响，仅随统计协调器健康状态。
    """

    def __init__(self, hass, stats_coordinator, boiler: XiaowoBoiler, metric: str, kind: str,
                 device_id):
        """初始化."""
        super().__init__(stats_coordinator)
        self._hass = hass
        self._boiler = boiler
        self._metric = metric
        self._kind = kind
        conf = BOILER_STATS_METRICS[metric]
        object_id = f"{kind}_{metric}"
        self._name = (f"今日{conf['name']}" if kind == "today" else f"本月{conf['name']}")
        self._icon = STATS_ICONS[metric]
        self._attr_unique_id = f"xiaowo.{device_id}Boiler_{object_id}"
        device_class, unit = STATS_DEVICE_CLASS[metric]
        self._attr_device_class = device_class
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        self._attr_native_unit_of_measurement = unit
        self._attr_suggested_display_precision = conf["precision"]

    @property
    def name(self):
        """返回实体的名字."""
        return self._name

    @property
    def unique_id(self) -> str | None:
        """Return a unique ID."""
        return self._attr_unique_id

    @property
    def icon(self):
        """返回icon属性."""
        return self._icon

    @property
    def available(self) -> bool:
        """统计轮询连续失败超过宽限阈值（约 1 小时）才不可用，与锅炉在线状态无关."""
        return self.coordinator.last_update_success or not self.coordinator.degraded

    @property
    def device_info(self) -> DeviceInfo:
        """归属到壁挂炉设备."""
        return DeviceInfo(
            identifiers={(DOMAIN, f"b{self._boiler.boiler_id}")},
            via_device=(DOMAIN, f"g{self._boiler.gateway_id}"),
        )

    @property
    def extra_state_attributes(self):
        """返回日/月统计列表（供卡片渲染与官方 App 一致的统计图表）。"""
        stats = self.coordinator.stats.get(self._boiler.boiler_id)
        if stats is None:
            return None
        entry = stats.data[self._metric]
        if self._kind == "today":
            return {
                "updated_date": entry.get("date"),
                "yesterday": stats.daily_value(self._metric, 1),
                "daily": entry.get("daily"),
            }
        return {
            "year": entry.get("year"),
            "year_total": stats.year_total(self._metric),
            "monthly": entry.get("monthly"),
        }

    @property
    def native_value(self):
        """返回当前状态；统计尚未成功拉取时为 None."""
        stats = self.coordinator.stats.get(self._boiler.boiler_id)
        if stats is None:
            return None
        if self._kind == "today":
            return stats.daily_value(self._metric)
        return stats.current_month_value(self._metric)
