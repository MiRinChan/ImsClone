import json
from luoka import binder, host, java, log, radio, storage, ui

CONFIG_VERSION_KEY = "vvb2060_config_version"
CONFIG_VERSION = 6
SHELL_PACKAGE = "com.android.shell"
STORAGE_KEY_LAST_RUN = "last_run"


def _is_zh():
    try:
        return str(host.locale() or "").startswith("zh")
    except Exception:
        return False


def _release(handle):
    if handle is not None:
        try:
            handle.release()
        except Exception:
            pass


def _current_hook():
    try:
        data = json.loads(context_json)
        if isinstance(data, dict):
            return str(data.get("hook", ""))
    except Exception:
        pass
    return ""


def _default_voice_sub_id():
    sm = None
    result = None
    err = None
    try:
        sm = java.class_("android.telephony.SubscriptionManager")
        result = int(sm.getDefaultVoiceSubscriptionId())
    except Exception as exc:
        err = exc
    _release(sm)
    if err is not None:
        raise err
    return result


def _active_sub_ids():
    return [int(x) for x in (radio.active_sub_ids() or [])]


def _read_voims_status():
    sub_id = None
    pm = None
    phone_binder = None
    stub = None
    phone = None
    result = None
    try:
        sub_id = _default_voice_sub_id()
        pm = java.class_("android.telephony.ims.ProvisioningManager")
        key = int(pm.field("KEY_VOIMS_OPT_IN_STATUS"))
        enabled = int(pm.field("PROVISIONING_VALUE_ENABLED"))
        phone_binder = binder.service("phone")
        stub = java.class_("com.android.internal.telephony.ITelephony$Stub")
        phone = stub.asInterface(phone_binder)
        value = int(phone.getImsProvisioningInt(sub_id, key))
        result = {
            "sub_id": sub_id,
            "key": key,
            "enabled_value": enabled,
            "value": value,
            "enabled": value == enabled,
            "error": None,
        }
    except Exception as exc:
        result = {
            "sub_id": sub_id,
            "key": None,
            "enabled_value": None,
            "value": None,
            "enabled": False,
            "error": str(exc),
        }
    _release(phone)
    _release(stub)
    _release(phone_binder)
    _release(pm)
    return result


def _show_volte():
    sub_id = None
    pm = None
    phone_binder = None
    stub = None
    phone = None
    result = None
    try:
        sub_id = _default_voice_sub_id()
        pm = java.class_("android.telephony.ims.ProvisioningManager")
        key = int(pm.field("KEY_VOIMS_OPT_IN_STATUS"))
        enabled = int(pm.field("PROVISIONING_VALUE_ENABLED"))
        phone_binder = binder.service("phone")
        stub = java.class_("com.android.internal.telephony.ITelephony$Stub")
        phone = stub.asInterface(phone_binder)
        value = int(phone.getImsProvisioningInt(sub_id, key))
        if value == enabled:
            result = {"sub_id": sub_id, "changed": False, "value": value, "error": None}
        else:
            phone.setImsProvisioningInt(sub_id, key, enabled)
            after = int(phone.getImsProvisioningInt(sub_id, key))
            result = {"sub_id": sub_id, "changed": True, "value": after, "error": None}
    except Exception as exc:
        msg = str(exc)
        log.warn("showVoLTE failed: " + msg)
        result = {"sub_id": sub_id, "changed": False, "value": None, "error": msg}
    _release(phone)
    _release(stub)
    _release(phone_binder)
    _release(pm)
    return result


def _open_carrier_config_bundle(sub_id):
    carrier_binder = None
    stub = None
    loader = None
    bundle = None
    err = None
    try:
        carrier_binder = binder.service("carrier_config")
        stub = java.class_("com.android.internal.telephony.ICarrierConfigLoader$Stub")
        loader = stub.asInterface(carrier_binder)
        last_err = None
        for call in (
            lambda: loader.getConfigForSubIdWithFeature(sub_id, SHELL_PACKAGE, None),
            lambda: loader.getConfigForSubId(sub_id, SHELL_PACKAGE),
            lambda: loader.getConfigForSubIdWithFeature(sub_id, None, None),
        ):
            try:
                bundle = call()
                last_err = None
                break
            except Exception as exc:
                last_err = exc
        if last_err is not None:
            raise last_err
    except Exception as exc:
        err = exc
    _release(loader)
    _release(stub)
    _release(carrier_binder)
    if err is not None:
        _release(bundle)
        raise err
    return bundle


def _get_config_version(sub_id):
    bundle = None
    result = 0
    err = None
    try:
        bundle = _open_carrier_config_bundle(sub_id)
        if bundle is not None:
            result = int(bundle.getInt(CONFIG_VERSION_KEY, 0))
    except Exception as exc:
        err = exc
    _release(bundle)
    if err is not None:
        raise err
    return result


def _need_override(sub_ids):
    if not sub_ids:
        return True
    for sub_id in sub_ids:
        try:
            ver = _get_config_version(sub_id)
            if ver != CONFIG_VERSION:
                return True
        except Exception:
            return True
    log.info("no need to override carrier config")
    return False


_CARRIER_CONFIG_SPEC = (
    ("KEY_SHOW_IMS_REGISTRATION_STATUS_BOOL", None, "bool", True),
    ("KEY_CARRIER_VOLTE_AVAILABLE_BOOL", None, "bool", True),
    ("KEY_CARRIER_SUPPORTS_SS_OVER_UT_BOOL", None, "bool", True),
    ("KEY_CARRIER_VT_AVAILABLE_BOOL", None, "bool", True),
    ("KEY_CARRIER_CROSS_SIM_IMS_AVAILABLE_BOOL", None, "bool", True),
    ("KEY_ENABLE_CROSS_SIM_CALLING_ON_OPPORTUNISTIC_DATA_BOOL", None, "bool", True),
    ("KEY_CARRIER_WFC_IMS_AVAILABLE_BOOL", None, "bool", True),
    ("KEY_CARRIER_WFC_SUPPORTS_WIFI_ONLY_BOOL", None, "bool", True),
    ("KEY_EDITABLE_WFC_MODE_BOOL", None, "bool", True),
    ("KEY_EDITABLE_WFC_ROAMING_MODE_BOOL", None, "bool", True),
    ("KEY_SHOW_WIFI_CALLING_ICON_IN_STATUS_BAR_BOOL", None, "bool", True),
    ("KEY_WFC_SPN_FORMAT_IDX_INT", None, "int", 6),
    ("KEY_EDITABLE_ENHANCED_4G_LTE_BOOL", None, "bool", True),
    ("KEY_HIDE_ENHANCED_4G_LTE_BOOL", None, "bool", False),
    ("KEY_HIDE_LTE_PLUS_DATA_ICON_BOOL", None, "bool", False),
    ("KEY_VONR_ENABLED_BOOL", None, "bool", True),
    ("KEY_VONR_SETTING_VISIBILITY_BOOL", None, "bool", True),
    ("KEY_CARRIER_NR_AVAILABILITIES_INT_ARRAY", None, "nr_array", None),
    ("KEY_5G_NR_SSRSRP_THRESHOLDS_INT_ARRAY", None, "int_array", [-128, -118, -108, -98]),
    (None, CONFIG_VERSION_KEY, "int", CONFIG_VERSION),
)


def _resolve_config_entries():
    ccm = java.class_("android.telephony.CarrierConfigManager")
    entries = []
    err = None
    try:
        nsa = int(ccm.field("CARRIER_NR_AVAILABILITY_NSA"))
        sa = int(ccm.field("CARRIER_NR_AVAILABILITY_SA"))
        for field_name, literal_key, kind, value in _CARRIER_CONFIG_SPEC:
            key = str(ccm.field(field_name)) if field_name is not None else literal_key
            display_name = field_name if field_name is not None else literal_key
            if kind == "nr_array":
                actual_value = [nsa, sa]
                actual_kind = "int_array"
            else:
                actual_value = value
                actual_kind = kind
            entries.append({
                "name": display_name,
                "key": key,
                "kind": actual_kind,
                "value": actual_value,
            })
    except Exception as exc:
        err = exc
    _release(ccm)
    if err is not None:
        raise err
    return entries


def _build_carrier_config():
    result = {}
    for entry in _resolve_config_entries():
        kind = entry["kind"]
        value = entry["value"]
        if kind == "bool":
            result[entry["key"]] = bool(value)
        elif kind == "int":
            result[entry["key"]] = {"__type__": "int", "value": int(value)}
        elif kind == "int_array":
            result[entry["key"]] = {"__type__": "int_array", "value": list(value)}
    return result


def _format_value(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        parts = []
        for x in value:
            parts.append(str(x))
        return "[" + ", ".join(parts) + "]"
    return str(value)


def _read_bundle_value(bundle, key, kind, arrays_cls):
    if bundle is None:
        return None
    if kind == "bool":
        return bool(bundle.getBoolean(key))
    if kind == "int":
        return int(bundle.getInt(key))
    if kind == "int_array":
        arr = None
        text = None
        err = None
        try:
            arr = bundle.getIntArray(key)
            if arr is None:
                text = "null"
            else:
                text = str(arrays_cls.toString(arr))
        except Exception as exc:
            err = exc
        _release(arr)
        if err is not None:
            raise err
        return text
    return None


def _read_config_entries_state(sub_ids):
    entries = []
    entries_error = None
    try:
        entries = _resolve_config_entries()
    except Exception as exc:
        entries_error = str(exc)
        return [], entries_error

    bundles = []
    arrays_cls = None
    if sub_ids:
        try:
            arrays_cls = java.class_("java.util.Arrays")
        except Exception:
            arrays_cls = None
        for sub_id in sub_ids:
            bundle = None
            try:
                bundle = _open_carrier_config_bundle(sub_id)
            except Exception:
                bundle = None
            bundles.append((sub_id, bundle))

    items = []
    for entry in entries:
        target = entry["value"]
        target_str = _format_value(target)
        observed = []
        all_match = bool(bundles)
        for sub_id, bundle in bundles:
            if bundle is None:
                observed.append("sub " + str(sub_id) + ": ?")
                all_match = False
                continue
            try:
                current = _read_bundle_value(bundle, entry["key"], entry["kind"], arrays_cls)
                if entry["kind"] == "int_array":
                    matched = str(current) == target_str
                    cur_str = str(current)
                else:
                    matched = current == target
                    cur_str = _format_value(current)
                if not matched:
                    all_match = False
                observed.append("sub " + str(sub_id) + ": " + cur_str)
            except Exception:
                all_match = False
                observed.append("sub " + str(sub_id) + ": ?")
        items.append({
            "name": entry["name"],
            "key": entry["key"],
            "target": target_str,
            "observed": observed,
            "matched": all_match if bundles else None,
        })

    for _, bundle in bundles:
        _release(bundle)
    _release(arrays_cls)
    return items, None


def _override_config(sub_ids):
    if not sub_ids:
        return {"applied": [], "skipped": True, "error": None}
    values = _build_carrier_config()
    persistent = True
    results = []
    for sub_id in sub_ids:
        call_error = None
        try:
            radio.override_carrier_config(sub_id, values, persistent)
        except Exception as exc:
            msg = str(exc)
            if "SecurityException" in msg or "InvocationTargetException" in msg:
                log.warn("overrideConfig failed for subId " + str(sub_id) + ": " + msg)
                if persistent:
                    persistent = False
                    try:
                        radio.override_carrier_config(sub_id, values, persistent)
                    except Exception as retry_exc:
                        call_error = str(retry_exc)
                else:
                    call_error = msg
            else:
                call_error = msg
        verified = None
        verify_error = None
        try:
            verified = _get_config_version(sub_id)
        except Exception as exc:
            verify_error = str(exc)
        ok = verified == CONFIG_VERSION
        if ok:
            log.info("overrideConfig succeeded for subId " + str(sub_id) + ", persistent=" + str(persistent).lower())
        else:
            detail = call_error or verify_error or ""
            log.error(
                "overrideConfig failed for subId "
                + str(sub_id)
                + ", persistent="
                + str(persistent).lower()
                + (" (" + detail + ")" if detail else "")
            )
        results.append({
            "sub_id": sub_id,
            "ok": ok,
            "persistent": persistent,
            "version": verified,
            "error": call_error or verify_error,
        })
    return {"applied": results, "skipped": False, "error": None}


def _collect_status():
    voims = _read_voims_status()
    subs = []
    sub_error = None
    try:
        sub_ids = _active_sub_ids()
    except Exception as exc:
        sub_ids = []
        sub_error = str(exc)
    for sub_id in sub_ids:
        try:
            ver = _get_config_version(sub_id)
            subs.append({"sub_id": sub_id, "version": ver, "ok": ver == CONFIG_VERSION, "error": None})
        except Exception as exc:
            subs.append({"sub_id": sub_id, "version": None, "ok": False, "error": str(exc)})
    need_ov = not subs
    if not need_ov:
        for item in subs:
            if not item["ok"]:
                need_ov = True
                break
    config_items, config_items_error = _read_config_entries_state(sub_ids)
    return {
        "voims": voims,
        "subs": subs,
        "sub_error": sub_error,
        "need_override": need_ov,
        "config_items": config_items,
        "config_items_error": config_items_error,
    }


def apply_ims(hook_name=""):
    voims_res = _show_volte()
    override_res = None
    run_error = None
    try:
        sub_ids = _active_sub_ids()
        if _need_override(sub_ids):
            override_res = _override_config(sub_ids)
        else:
            override_res = {"applied": [], "skipped": True, "error": None}
    except Exception as exc:
        run_error = str(exc)
        log.error("apply_ims failed: " + run_error)

    summary = {
        "hook": hook_name or _current_hook() or "manual",
        "voims": voims_res,
        "override": override_res,
        "error": run_error,
    }
    try:
        storage.set(STORAGE_KEY_LAST_RUN, summary)
    except Exception:
        pass
    return summary


def on_start():
    apply_ims("onStart")


def on_boot():
    apply_ims("onBoot")


def _format_last_run(last_run, zh):
    if not isinstance(last_run, dict):
        return None
    hook = str(last_run.get("hook") or "")
    err = last_run.get("error")
    if err:
        text = ("上次执行失败 (" + hook + ")：" if zh else "Last run failed (" + hook + "): ") + str(err)
        return ui.StatusBanner(text, is_error=True)

    ov = last_run.get("override") or {}
    applied = ov.get("applied") or []
    voims = last_run.get("voims") or {}
    parts = []
    if voims.get("error"):
        parts.append(("VoIMS 错误" if zh else "VoIMS error"))
    elif voims.get("changed"):
        parts.append(("VoIMS 已开启" if zh else "VoIMS enabled"))
    else:
        parts.append(("VoIMS 无需修改" if zh else "VoIMS unchanged"))

    if ov.get("skipped"):
        parts.append(("无需覆盖配置" if zh else "CarrierConfig skipped"))
    elif applied:
        ok_count = 0
        for r in applied:
            if r.get("ok"):
                ok_count += 1
        total = len(applied)
        mode = "persistent" if applied[-1].get("persistent") else "temporary"
        if zh:
            parts.append("配置覆盖 " + str(ok_count) + "/" + str(total) + " (" + mode + ")")
        else:
            parts.append("CarrierConfig " + str(ok_count) + "/" + str(total) + " (" + mode + ")")

    has_override_error = False
    for r in applied:
        if not r.get("ok"):
            has_override_error = True
            break
    is_err = bool(voims.get("error")) or has_override_error
    prefix = ("上次执行 (" + hook + ")：" if zh else "Last run (" + hook + "): ")
    return ui.StatusBanner(prefix + " · ".join(parts), is_error=is_err)


def _render_view(status, last_run, zh, running_busy=False):
    nodes = []

    banner = _format_last_run(last_run, zh)
    if banner is not None:
        nodes.append(banner)

    voims = status["voims"]
    if voims["error"]:
        voims_trailing = "读取失败" if zh else "Error"
        voims_sub = str(voims["error"])
    else:
        voims_trailing = ("已开启" if zh else "Enabled") if voims["enabled"] else ("未开启" if zh else "Disabled")
        voims_sub = ("默认语音订阅 " if zh else "Default voice sub ") + str(voims["sub_id"]) + " · value=" + str(voims["value"])

    nodes.append(ui.Section("VoIMS 选项" if zh else "VoIMS Opt-in"))
    nodes.append(
        ui.ListItem(
            "voims_status",
            "KEY_VOIMS_OPT_IN_STATUS",
            subtitle=voims_sub,
            trailing=voims_trailing,
        )
    )

    nodes.append(ui.Section("CarrierConfig 状态" if zh else "CarrierConfig Status"))
    if status["sub_error"]:
        nodes.append(ui.StatusBanner(str(status["sub_error"]), is_error=True))
    elif not status["subs"]:
        nodes.append(
            ui.Text(
                "未检测到活动订阅（运行脚本时将尝试执行覆盖）" if zh else "No active subscriptions detected (script will still run override check)",
                style="muted",
            )
        )
    else:
        for item in status["subs"]:
            sub_id = item["sub_id"]
            if item["error"]:
                trailing = "读取失败" if zh else "Error"
                sub_text = str(item["error"])
            else:
                ver = item["version"]
                trailing = ("已生效 (v" + str(ver) + ")" if zh else "Applied (v" + str(ver) + ")") if item["ok"] else ("需覆盖 (v" + str(ver) + ")" if zh else "Needs override (v" + str(ver) + ")")
                sub_text = CONFIG_VERSION_KEY + " = " + str(ver) + " / " + str(CONFIG_VERSION)
            nodes.append(
                ui.ListItem(
                    "sub_" + str(sub_id),
                    ("订阅 " if zh else "Sub ") + str(sub_id),
                    subtitle=sub_text,
                    trailing=trailing,
                )
            )

    nodes.append(ui.Section("修改的选项" if zh else "Overridden Options"))
    if status["config_items_error"]:
        nodes.append(ui.StatusBanner(str(status["config_items_error"]), is_error=True))
    else:
        for idx, item in enumerate(status["config_items"]):
            target_label = ("目标：" if zh else "Target: ") + item["target"]
            if item["observed"]:
                sub_text = target_label + " · " + " / ".join(item["observed"])
            else:
                sub_text = target_label
            if item["matched"] is True:
                trailing = "✓ " + item["target"]
            elif item["matched"] is False:
                trailing = "✗ " + item["target"]
            else:
                trailing = item["target"]
            nodes.append(
                ui.ListItem(
                    "cfg_" + str(idx),
                    item["name"],
                    subtitle=sub_text,
                    trailing=trailing,
                )
            )

    nodes.append(ui.Section("操作" if zh else "Actions"))
    nodes.append(
        ui.Row([
            ui.Button(
                "rerun",
                "重新运行脚本" if zh else "Re-run script",
                primary=True,
                enabled=not running_busy,
                icon="play",
            ),
            ui.Button(
                "refresh",
                "刷新状态" if zh else "Refresh status",
                enabled=not running_busy,
                icon="refresh",
            ),
        ])
    )
    return nodes


def on_user_open(view: ui.Session):
    zh = _is_zh()
    status = _collect_status()
    last_run = storage.get(STORAGE_KEY_LAST_RUN, None)

    while view.running():
        view.render(_render_view(status, last_run, zh), title="ImsClone")
        event = view.wait_event()
        if event.type == "click" and event.id == "rerun":
            view.render(_render_view(status, last_run, zh, running_busy=True), title="ImsClone")
            last_run = apply_ims("manual")
            status = _collect_status()
        elif event.type == "click" and event.id == "refresh":
            status = _collect_status()
            last_run = storage.get(STORAGE_KEY_LAST_RUN, None)
