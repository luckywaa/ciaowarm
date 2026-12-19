import asyncio
from datetime import timedelta

import aiohttp

from homeassistant.components.logbook import async_log_entry
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .const import (
    CN_TZ,
    DOMAIN,
    LOGGER,
    REQUEST_URL_PREFIX,
    CONF_PHONE,
    CONF_KEY,
    BOILER_STATS_METRICS,
    WORK_MODE_LABELS,
    XiaowoApiError,
    XiaowoDevice, XiaowoThermostat, XiaowoBoiler, XiaowoExtBoiler,
    XiaowoManifold, XiaowoBoilerStats,
)

GATEWAY_PLATFORMS = [
    Platform.SENSOR,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.CLIMATE,
]

UPDATE_INTERVAL = timedelta(seconds=20)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10)

# 不再由本集成提供、升级后需从实体注册表移除的旧实体（按 unique_id 后缀匹配），
# 避免残留不可用的孤儿实体。现行实体沿用的 object_id（各开关、各目标温度）不能列入：
# 注册表在移除后会记住该条目并在同一 unique_id 重建时恢复，先删后建虽不丢设置，但平添无谓事件
STALE_ENTITY_SUFFIXES = (
    "Thermostat_work_mode",
    "Boiler_water_heater",
)

# v0.1.x 的二值控件是 select 实体，v0.2.0 起改为 switch 并沿用相同 unique_id。
# 注册表以（实体域、平台、unique_id）为键，旧 select 条目不会被 switch 实体认领，
# 从 v0.1.x 直接升级时需单独清理。只能限定实体域为 select 清理：
# 按后缀一刀切会连现行的 switch 实体一起删掉
LEGACY_SELECT_SUFFIXES = (
    "Boiler_switch_ctrl",
    "Boiler_season_ctrl",
    "Boiler_dhw_trg_temp",
    "Boiler_auto_ctrl",
    "Boiler_dhw_preheat_status",
    "Ext_boiler_auto_ctrl",
    "Ext_boiler_ch_enable",
    "Ext_boiler_dhw_enable",
)

# climate 预设模式属于实体属性变化，原生 Logbook 只按状态值渲染、不会显示；
# 开关/数值实体的状态变化原生已有记录，不要注入。
# 轮询确认模式变化后补写中文 Logbook 条目，App 端等外部操作同样生效。

# 云端在设备链路抖动/离线时会短暂把温度类字段清零（目标温度非合法设定：温控器 5–35℃、
# 采暖水/卫浴水目标温度 30–60℃；室内温度/修正后室内温度为绝对温度，0℃ 非合理读数），
# 这类 0 值不采用：轮询时沿用上一轮值，避免实体属性闪变与「调整为 0℃」的假日志
ZERO_GLITCH_FIELDS = (
    "trg_temp_leave",
    "trg_temp_home",
    "trg_temp_sleep",
    "heating_trg_temp",
    "dhw_trg_temp",
    "room_temp",
    "room_temp_correct",
)

# 云端偶发把壁挂炉整包数值清零（2026-12-16 17:22 实测：目标温度、出水/回水温度、水压同一轮全为 0，
# 约 40 秒后恢复，期间火焰与室温正常）。测量值单独为 0 未必是假数据（如真实泄压时水压为 0 而水温正常），
# 因此只在下列字段同一轮全部为 0 时判定为整包抖动，这几个测量值也沿用上一轮值；
# 在线标志、开关、故障码等其余字段照常更新
BOILER_WHOLE_ZERO_FIELDS = (
    "heating_trg_temp",
    "dhw_trg_temp",
    "heating_water_temp",
    "dhw_water_temp",
    "heating_return_water_temp",
    "dhw_return_water_temp",
    "water_pressure_value",
)

# 轮询连续失败达到该次数（20 秒 × 15 ≈ 5 分钟）才将实体置为不可用：
# 短暂网络/DNS 抖动期间实体保持可用并沿用最后一轮数据（设备离线不受此宽限影响）
UNAVAILABLE_AFTER_FAILURES = 15

STATS_UPDATE_INTERVAL = timedelta(minutes=15)

# 统计轮询连续失败达到该次数（15 分钟 × 4 ≈ 1 小时）统计实体才置为不可用
STATS_UNAVAILABLE_AFTER_FAILURES = 4

DAILY_STATS_DAYS = 30


async def async_fetch_manifold_info(hass: HomeAssistant, phone: str, token: str) -> list:
    """调用集分水器信息接口，返回 message_info；接口错误抛 XiaowoApiError，网络错误抛 aiohttp 异常。"""
    _url = REQUEST_URL_PREFIX + "/ciaowarm/hass/v1/manifold/info?phone=" + phone
    session = async_get_clientsession(hass)
    async with session.get(_url, headers={'token': token},
                           timeout=REQUEST_TIMEOUT) as response:
        json_data = await response.json()
    if not isinstance(json_data, dict):
        raise XiaowoApiError("接口返回格式异常")
    message_code = json_data.get("message_code")
    if message_code != 0:
        raise XiaowoApiError(json_data.get("message_info", "未知错误"))
    return json_data.get("message_info") or []


async def _async_fetch_stats_list(hass: HomeAssistant, token: str, url: str,
                                  params: dict) -> list:
    """调用统计接口，返回 message_info 列表；接口错误抛 XiaowoApiError。"""
    session = async_get_clientsession(hass)
    async with session.get(url, params=params, headers={'token': token},
                           timeout=REQUEST_TIMEOUT) as response:
        json_data = await response.json()
    if not isinstance(json_data, dict):
        raise XiaowoApiError("接口返回格式异常")
    message_code = json_data.get("message_code")
    if message_code != 0:
        raise XiaowoApiError(json_data.get("message_info", "未知错误"))
    return json_data.get("message_info") or []


async def async_fetch_boiler_daily_stats(hass: HomeAssistant, phone: str, token: str,
                                         gateway_id, boiler_id, metric: str,
                                         start_time: str, end_time: str) -> list:
    """按天统计接口（start_time/end_time 为 YYYY-MM-DD），返回 message_info 列表。"""
    conf = BOILER_STATS_METRICS[metric]
    return await _async_fetch_stats_list(
        hass, token, REQUEST_URL_PREFIX + conf["day_path"],
        {"phone": phone, "gateway_id": gateway_id, "boiler_id": boiler_id,
         "start_time": start_time, "end_time": end_time})


async def async_fetch_boiler_monthly_stats(hass: HomeAssistant, phone: str, token: str,
                                           gateway_id, boiler_id, metric: str,
                                           query_year: int) -> list:
    """按月统计接口（query_year 为年份数字），返回 message_info 列表。"""
    conf = BOILER_STATS_METRICS[metric]
    return await _async_fetch_stats_list(
        hass, token, REQUEST_URL_PREFIX + conf["month_path"],
        {"phone": phone, "gateway_id": gateway_id, "boiler_id": boiler_id,
         "query_time": query_year})


async def async_fetch_device_info(hass: HomeAssistant, phone: str, token: str) -> list:
    """调用设备信息接口，返回 message_info；接口错误抛 XiaowoApiError，网络错误抛 aiohttp 异常。"""
    _device_info_url = REQUEST_URL_PREFIX + "/ciaowarm/hass/v1/device/info?phone=" + phone
    session = async_get_clientsession(hass)
    async with session.get(_device_info_url, headers={'token': token},
                           timeout=REQUEST_TIMEOUT) as response:
        json_data = await response.json()
    message_code = json_data.get("message_code")
    if message_code != 0:
        raise XiaowoApiError(json_data.get("message_info", "未知错误"))
    return json_data.get("message_info") or []


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up ciaowarm from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    phone = entry.data[CONF_PHONE]
    access_token = entry.data[CONF_KEY]

    try:
        message_info = await async_fetch_device_info(hass, phone, access_token)
    except XiaowoApiError as err:
        LOGGER.error("接口返回错误：%s", err)
        return False
    except (asyncio.TimeoutError, aiohttp.ClientError):
        LOGGER.error("访问接口失败：%s", REQUEST_URL_PREFIX)
        return False

    device_registry = dr.async_get(hass)
    device_list: list[XiaowoDevice] = []
    for item in message_info:
        gateway_id = item.get('gateway_id')
        gateway_device_id = "g" + str(gateway_id)
        # 网关父设备需先于子设备创建，温控器/壁挂炉/第三方壁挂炉经由它建立 via 关联，
        # 各设备页显示「通过 小沃网关 连接」，网关页列出同网关全部设备
        # （via_device 标识符形态 HA 2027.8 起移除，届时需迁移到 via_device_id）
        device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, gateway_device_id)},
            manufacturer="IWARM TECH CO., LTD.",
            name=f"小沃网关 {gateway_id}",
            model="gateway",
        )
        for gateway_item in item:
            if gateway_item == "thermostats":
                thermostats = item[gateway_item]
                for thermostat in thermostats:
                    device_list.append(XiaowoThermostat(phone, access_token, gateway_id, thermostat))
                    thermostat_id = "t" + str(thermostat["thermostat_id"])
                    device_registry.async_get_or_create(
                        config_entry_id=entry.entry_id,
                        identifiers={(DOMAIN, thermostat_id)},
                        manufacturer="IWARM TECH CO., LTD.",
                        name=thermostat["thermostat_name"],
                        model=f"thermostat",
                        via_device=(DOMAIN, gateway_device_id),
                    )
            if gateway_item == "boilers":
                boilers = item[gateway_item]
                for boiler in boilers:
                    device_list.append(XiaowoBoiler(phone, access_token, gateway_id, boiler))
                    boiler_id = "b" + str(boiler["boiler_id"])
                    device_registry.async_get_or_create(
                        config_entry_id=entry.entry_id,
                        identifiers={(DOMAIN, boiler_id)},
                        manufacturer="IWARM TECH CO., LTD.",
                        name="小沃壁挂炉",
                        model=f"boiler",
                        via_device=(DOMAIN, gateway_device_id),
                    )
            if gateway_item == "extBoiler":
                ext_boiler = item[gateway_item]
                device_list.append(XiaowoExtBoiler(phone, access_token, gateway_id, ext_boiler))
                ext_boiler_id = "e" + str(gateway_id)
                device_registry.async_get_or_create(
                    config_entry_id=entry.entry_id,
                    identifiers={(DOMAIN, ext_boiler_id)},
                    manufacturer="IWARM TECH CO., LTD.",
                    name="第三方壁挂炉",
                    model=f"extBoiler",
                    via_device=(DOMAIN, gateway_device_id),
                )

    # 集分水器信息：账户无集分水器或接口异常时仅记录日志，不影响其他设备接入
    try:
        manifold_message_info = await async_fetch_manifold_info(hass, phone, access_token)
    except XiaowoApiError as err:
        LOGGER.warning("集分水器接口返回错误：%s", err)
        manifold_message_info = []
    except (asyncio.TimeoutError, aiohttp.ClientError):
        LOGGER.warning("访问集分水器接口失败：%s", REQUEST_URL_PREFIX)
        manifold_message_info = []

    for item in manifold_message_info:
        gateway_id = item.get('gateway_id')
        if not item.get("manifolds"):
            continue
        gateway_device_id = "g" + str(gateway_id)
        # 网关父设备可能尚未创建（仅出现在集分水器接口中的网关），先补建
        device_registry.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, gateway_device_id)},
            manufacturer="IWARM TECH CO., LTD.",
            name=f"小沃网关 {gateway_id}",
            model="gateway",
        )
        for manifold in item["manifolds"]:
            manifold_obj = XiaowoManifold(phone, access_token, gateway_id, manifold)
            device_list.append(manifold_obj)
            manifold_device_id = "m" + str(manifold.get('manifold_id'))
            device_registry.async_get_or_create(
                config_entry_id=entry.entry_id,
                identifiers={(DOMAIN, manifold_device_id)},
                manufacturer="IWARM TECH CO., LTD.",
                name=manifold.get('name') or "集分水器",
                model="manifold",
                via_device=(DOMAIN, gateway_device_id),
            )
            # 已接线回路各注册独立阀门子设备，挂在集分水器下；
            # 空槽位（离线/0 步/无温控器）跳过；manifold_id 编入标识避免多台集分水器冲突
            for valve in sorted(manifold_obj.valves.values(),
                                key=lambda v: v.valve_id or 0):
                if valve.configured:
                    device_registry.async_get_or_create(
                        config_entry_id=entry.entry_id,
                        identifiers={(DOMAIN, f"v{manifold_obj.manifold_id}_{valve.valve_id}")},
                        manufacturer="IWARM TECH CO., LTD.",
                        name=f"{valve.valve_id}号阀",
                        model="valve",
                        via_device=(DOMAIN, manifold_device_id),
                    )

    # 阀门 th_id 关联温控器名称，供实体属性展示
    _link_valve_thermostat_names(device_list)

    coordinator = XiaowoCoordinator(hass, phone, access_token, device_list)
    await coordinator.async_config_entry_first_refresh()

    # 壁挂炉用量统计（日/月列表）：低频轮询，与实时设备轮询隔离；
    # 启动时后台刷新一次，统计接口异常不影响主设备接入
    boilers = [device for device in device_list if isinstance(device, XiaowoBoiler)]
    stats_coordinator = None
    if boilers:
        stats_coordinator = XiaowoStatsCoordinator(hass, phone, access_token, boilers)
        await stats_coordinator.async_refresh()

    hass.data[DOMAIN][entry.entry_id] = {
        "coordinator": coordinator,
        "stats_coordinator": stats_coordinator,
        "devices": device_list,
    }

    _async_register_services(hass)

    _async_remove_stale_entities(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, GATEWAY_PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(update_listener))

    return True


def _async_remove_stale_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """移除不再由本集成提供的旧实体（旧工作模式传感器、热水器实体、v0.1.x 的 select 控件残留）。"""
    entity_registry = er.async_get(hass)
    for registry_entry in list(entity_registry.entities.values()):
        if registry_entry.platform != DOMAIN:
            continue
        if registry_entry.config_entry_id != entry.entry_id:
            continue
        unique_id = registry_entry.unique_id
        is_stale = unique_id.endswith(STALE_ENTITY_SUFFIXES) or (
            registry_entry.domain == "select"
            and unique_id.endswith(LEGACY_SELECT_SUFFIXES))
        if is_stale:
            entity_registry.async_remove(registry_entry.entity_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, GATEWAY_PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
        # 最后一个配置项卸载时移除统计查询服务
        if not hass.data[DOMAIN]:
            hass.services.async_remove(DOMAIN, SERVICE_DAILY_STATS)
            hass.services.async_remove(DOMAIN, SERVICE_MONTHLY_STATS)
    return unload_ok


async def update_listener(hass: HomeAssistant, config_entry: ConfigEntry) -> None:
    """Handle options update."""
    await hass.config_entries.async_reload(config_entry.entry_id)


def _link_valve_thermostat_names(device_list: list[XiaowoDevice]) -> None:
    """把各阀门 th_id 关联到温控器名称，供实体属性展示。"""
    names = {device.thermostat_id: device.thermostat_name
             for device in device_list if isinstance(device, XiaowoThermostat)}
    for device in device_list:
        if isinstance(device, XiaowoManifold):
            for valve in device.valves.values():
                valve.thermostat_name = names.get(valve.th_id)


SERVICE_DAILY_STATS = "get_boiler_daily_stats"
SERVICE_MONTHLY_STATS = "get_boiler_monthly_stats"


def _collect_boilers(hass: HomeAssistant) -> list[XiaowoBoiler]:
    """汇集所有配置项下的小沃壁挂炉（第三方壁挂炉无统计接口，不参与）。"""
    boilers: list[XiaowoBoiler] = []
    for data in hass.data.get(DOMAIN, {}).values():
        if isinstance(data, dict):
            boilers.extend(device for device in data.get("devices", [])
                           if isinstance(device, XiaowoBoiler))
    return boilers


def _select_boiler(boilers: list[XiaowoBoiler], boiler_id) -> XiaowoBoiler:
    """按 boiler_id 选取壁挂炉；仅一台且未指定时自动选取，0 台或多台未指定时报错提示。"""
    if not boilers:
        raise ServiceValidationError("当前账号下没有支持用量统计的小沃壁挂炉")
    if boiler_id is not None:
        try:
            target_id = int(boiler_id)
        except (TypeError, ValueError) as err:
            raise ServiceValidationError(f"无效的 boiler_id：{boiler_id}") from err
        for boiler in boilers:
            if boiler.boiler_id == target_id:
                return boiler
        raise ServiceValidationError(
            f"未找到 ID 为 {target_id} 的壁挂炉，可用 ID："
            + "、".join(str(boiler.boiler_id) for boiler in boilers))
    if len(boilers) == 1:
        return boilers[0]
    raise ServiceValidationError(
        "存在多台壁挂炉，请通过 boiler_id 指定，可用 ID："
        + "、".join(str(boiler.boiler_id) for boiler in boilers))


def _async_register_services(hass: HomeAssistant) -> None:
    """注册统计查询服务（带返回值），重复设置时仅注册一次。"""
    if hass.services.has_service(DOMAIN, SERVICE_DAILY_STATS):
        return

    async def handle_daily_stats(call):
        metric = call.data.get("metric", "gas")
        conf = BOILER_STATS_METRICS.get(metric)
        if conf is None:
            raise ServiceValidationError(
                f"不支持的统计维度：{metric}（可选 {'/'.join(BOILER_STATS_METRICS)}）")
        start_time = str(call.data.get("start_time", ""))
        end_time = str(call.data.get("end_time", ""))
        parsed_start = dt_util.parse_date(start_time)
        parsed_end = dt_util.parse_date(end_time)
        if not parsed_start:
            raise ServiceValidationError("start_time 需为 YYYY-MM-DD 格式的有效日期")
        if not parsed_end:
            raise ServiceValidationError("end_time 需为 YYYY-MM-DD 格式的有效日期")
        if parsed_start > parsed_end:
            raise ServiceValidationError("start_time 不能晚于 end_time")
        boiler = _select_boiler(_collect_boilers(hass), call.data.get("boiler_id"))
        try:
            items = await async_fetch_boiler_daily_stats(
                hass, boiler.phone, boiler.token, boiler.gateway_id, boiler.boiler_id,
                metric, start_time, end_time)
        except XiaowoApiError as err:
            raise HomeAssistantError(f"统计接口返回错误：{err}") from err
        except (asyncio.TimeoutError, aiohttp.ClientError) as err:
            raise HomeAssistantError("访问统计接口失败，请检查网络后重试") from err
        field = conf["field"]
        return {
            "gateway_id": boiler.gateway_id,
            "boiler_id": boiler.boiler_id,
            "metric": metric,
            "unit": conf["unit"],
            "start_time": start_time,
            "end_time": end_time,
            "total": round(sum(item.get(field) or 0 for item in items), 3),
            "items": items,
        }

    async def handle_monthly_stats(call):
        metric = call.data.get("metric", "gas")
        conf = BOILER_STATS_METRICS.get(metric)
        if conf is None:
            raise ServiceValidationError(
                f"不支持的统计维度：{metric}（可选 {'/'.join(BOILER_STATS_METRICS)}）")
        now = dt_util.now(CN_TZ)
        raw_year = call.data.get("year")
        if raw_year is None:
            year = now.year
        else:
            try:
                year = int(raw_year)
            except (TypeError, ValueError) as err:
                raise ServiceValidationError(f"无效的年份：{raw_year}") from err
            if year < 2000 or year > 2100:
                raise ServiceValidationError(f"年份超出有效范围：{year}")
        boiler = _select_boiler(_collect_boilers(hass), call.data.get("boiler_id"))
        try:
            items = await async_fetch_boiler_monthly_stats(
                hass, boiler.phone, boiler.token, boiler.gateway_id, boiler.boiler_id,
                metric, year)
        except XiaowoApiError as err:
            raise HomeAssistantError(f"统计接口返回错误：{err}") from err
        except (asyncio.TimeoutError, aiohttp.ClientError) as err:
            raise HomeAssistantError("访问统计接口失败，请检查网络后重试") from err
        field = conf["field"]
        return {
            "gateway_id": boiler.gateway_id,
            "boiler_id": boiler.boiler_id,
            "metric": metric,
            "unit": conf["unit"],
            "year": year,
            "total": round(sum(item.get(field) or 0 for item in items), 3),
            "items": items,
        }

    hass.services.async_register(
        DOMAIN, SERVICE_DAILY_STATS, handle_daily_stats,
        supports_response=SupportsResponse.ONLY)
    hass.services.async_register(
        DOMAIN, SERVICE_MONTHLY_STATS, handle_monthly_stats,
        supports_response=SupportsResponse.ONLY)


class XiaowoCoordinator(DataUpdateCoordinator[list[XiaowoDevice]]):
    """轮询云端设备信息并更新共享数据模型对象。"""

    def __init__(self, hass: HomeAssistant, phone: str, token: str, device_list: list[XiaowoDevice]):
        """Initialize coordinator."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self._phone = phone
        self._token = token
        self.device_list = device_list
        self._consecutive_failures = 0

    @property
    def degraded(self) -> bool:
        """连续失败是否已超过宽限阈值（约 5 分钟），此时实体才置为不可用。"""
        return self._consecutive_failures >= UNAVAILABLE_AFTER_FAILURES

    async def _async_update_data(self) -> list[XiaowoDevice]:
        """拉取设备信息并更新数据模型，失败抛 UpdateFailed。"""
        try:
            message_info = await async_fetch_device_info(self.hass, self._phone, self._token)
        except XiaowoApiError as err:
            self._consecutive_failures += 1
            raise UpdateFailed(f"接口返回错误：{err}") from err
        except (asyncio.TimeoutError, aiohttp.ClientError) as err:
            self._consecutive_failures += 1
            raise UpdateFailed(f"访问云端接口失败：{err}") from err
        self._consecutive_failures = 0

        for item in message_info:
            gateway_id = item.get('gateway_id')
            for gateway_item in item:
                if gateway_item == "thermostats":
                    for thermostat in item[gateway_item]:
                        for device in self.device_list:
                            if isinstance(device, XiaowoThermostat):
                                if device.thermostat_id == thermostat.get('thermostat_id'):
                                    thermostat = self._drop_zero_glitch(device, thermostat)
                                    self._log_thermostat_changes(device, thermostat)
                                    device.update(thermostat)
                if gateway_item == "boilers":
                    for boiler in item[gateway_item]:
                        for device in self.device_list:
                            if isinstance(device, XiaowoBoiler):
                                if device.boiler_id == boiler.get('boiler_id'):
                                    boiler = self._drop_zero_glitch(device, boiler)
                                    device.update(boiler)
                if gateway_item == "extBoiler":
                    ext_boiler = item[gateway_item]
                    for device in self.device_list:
                        if isinstance(device, XiaowoExtBoiler):
                            if device.gateway_id == gateway_id:
                                device.update(ext_boiler)

        # 集分水器仅在存在该设备时才随轮询拉取；偶发失败保留旧值，不影响其他设备
        if any(isinstance(device, XiaowoManifold) for device in self.device_list):
            try:
                manifold_message_info = await async_fetch_manifold_info(
                    self.hass, self._phone, self._token)
            except XiaowoApiError as err:
                LOGGER.warning("集分水器接口返回错误：%s", err)
            except (asyncio.TimeoutError, aiohttp.ClientError) as err:
                LOGGER.warning("访问集分水器接口失败：%s", err)
            else:
                for item in manifold_message_info:
                    gateway_id = item.get('gateway_id')
                    for manifold in item.get("manifolds") or []:
                        for device in self.device_list:
                            if (isinstance(device, XiaowoManifold)
                                    and device.gateway_id == gateway_id
                                    and device.manifold_id == manifold.get('manifold_id')):
                                device.update(manifold)
            _link_valve_thermostat_names(self.device_list)
        return self.device_list

    @staticmethod
    def _drop_zero_glitch(device: XiaowoDevice, payload: dict) -> dict:
        """云端抖动清零时沿用上一轮值，并以 debug 日志留痕便于定位。"""
        # 整包清零要先判定：目标温度一经逐项替换就不再满足「全为 0」
        whole_zero = (isinstance(device, XiaowoBoiler)
                      and all(payload.get(field) == 0 for field in BOILER_WHOLE_ZERO_FIELDS))
        for field in ZERO_GLITCH_FIELDS:
            if payload.get(field) == 0:
                LOGGER.debug("云端将 %s 清零，疑为链路抖动，沿用上一轮值", field)
                payload[field] = getattr(device, field, None)
        if whole_zero:
            LOGGER.debug("云端将壁挂炉整包数值清零，疑为链路抖动，测量值沿用上一轮值")
            for field in BOILER_WHOLE_ZERO_FIELDS:
                payload[field] = getattr(device, field, None)
        return payload

    def _logbook_entry(self, name: str, message: str, platform: Platform, unique_id: str) -> None:
        """写入一条 Logbook 条目并归属到对应实体。"""
        entity_id = er.async_get(self.hass).async_get_entity_id(platform, DOMAIN, unique_id)
        async_log_entry(self.hass, name, message, DOMAIN, entity_id)

    def _log_thermostat_changes(self, device: XiaowoThermostat, thermostat: dict) -> None:
        """轮询确认温控器模式变化后补写 Logbook（预设属属性变化，原生不显示）。"""
        unique_id = f"xiaowo.t{device.thermostat_id}Thermostat_climate"
        name = device.thermostat_name or "小沃温控器"
        old_mode = device.work_mode
        new_mode = thermostat.get("work_mode")
        if old_mode is not None and new_mode is not None and old_mode != new_mode:
            self._logbook_entry(
                name,
                f"模式由「{WORK_MODE_LABELS.get(old_mode, old_mode)}」"
                f"切换为「{WORK_MODE_LABELS.get(new_mode, new_mode)}」",
                Platform.CLIMATE,
                unique_id,
            )


class XiaowoStatsCoordinator(DataUpdateCoordinator[dict]):
    """低频轮询壁挂炉用量统计（近 30 天按天列表 + 当年按月列表），与实时设备轮询隔离。"""

    def __init__(self, hass: HomeAssistant, phone: str, token: str,
                 boilers: list[XiaowoBoiler]):
        """Initialize coordinator."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN + "-stats",
            update_interval=STATS_UPDATE_INTERVAL,
        )
        self._phone = phone
        self._token = token
        self.boilers = boilers
        self._consecutive_failures = 0
        # boiler_id -> 各维度日/月统计数据
        self.stats: dict[int, XiaowoBoilerStats] = {
            boiler.boiler_id: XiaowoBoilerStats() for boiler in boilers
        }

    @property
    def degraded(self) -> bool:
        """连续失败是否已超过宽限阈值（约 1 小时），此时统计实体才置为不可用。"""
        return self._consecutive_failures >= STATS_UNAVAILABLE_AFTER_FAILURES

    async def _async_update_data(self) -> dict:
        """拉取各壁挂炉各维度日/月统计；单项失败沿用旧值，全部失败才计为失败。"""
        now = dt_util.now(CN_TZ)
        today = now.date()
        start_date = min(today - timedelta(days=DAILY_STATS_DAYS - 1),
                         today.replace(day=1))
        year = today.year
        month = today.month

        tasks = []
        for boiler in self.boilers:
            for metric in BOILER_STATS_METRICS:
                tasks.append((boiler, metric, "daily", async_fetch_boiler_daily_stats(
                    self.hass, self._phone, self._token, boiler.gateway_id,
                    boiler.boiler_id, metric, start_date.isoformat(), today.isoformat())))
                tasks.append((boiler, metric, "monthly", async_fetch_boiler_monthly_stats(
                    self.hass, self._phone, self._token, boiler.gateway_id,
                    boiler.boiler_id, metric, year)))

        results = await asyncio.gather(*(task[3] for task in tasks), return_exceptions=True)

        fetched: dict[int, dict] = {}
        failures = 0
        for (boiler, metric, kind, _coro), result in zip(tasks, results):
            if isinstance(result, asyncio.CancelledError):
                raise result
            if isinstance(result, BaseException):
                failures += 1
                LOGGER.warning("壁挂炉 %s 统计接口请求失败（%s/%s）：%s",
                               boiler.boiler_id, metric, kind, result)
                continue
            fetched.setdefault(boiler.boiler_id, {}).setdefault(metric, {})[kind] = result

        if failures == len(tasks):
            self._consecutive_failures += 1
            raise UpdateFailed(f"壁挂炉统计接口请求全部失败（{failures} 项）")
        self._consecutive_failures = 0

        for boiler_id, metric_data in fetched.items():
            stats = self.stats.get(boiler_id)
            if stats is None:
                continue
            for metric, kinds in metric_data.items():
                if "daily" in kinds:
                    stats.set_daily(metric, kinds["daily"], today.isoformat())
                if "monthly" in kinds:
                    stats.set_monthly(metric, kinds["monthly"], year, year, month)
        return self.stats
