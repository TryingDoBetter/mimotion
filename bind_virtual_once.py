"""One authorized virtual-device trial. Never deletes existing devices.
Protocol: sagehere/steps ea4914039b7699ea839ed2c128a32ae9271076fa.
"""
import json
import os
import secrets
import sys
import time
import requests
import main

def get_device_list(app_token, userid, client=requests) -> list[dict]:
    """Return the toolbox device-list response, or raise a safe request error."""
    url = "https://api-mifit-cn.huami.com/v1/device/lists.json"
    now = int(time.time())
    params = {
        "t": now, "callid": now, "userid": userid, "device": "android_35",
        "device_type": "android_phone", "enableMultiDevice": "true", "v": "2.0",
        "lang": "zh_CN", "channel": "Normal", "country": "CN",
        "timezone": "Asia/Shanghai", "cv": "50813_6.14.0",
    }
    headers = {"apptoken": app_token, "User-Agent": "MiFit6.14.0 (2211133C; Android 15; Density/2.75)"}
    try:
        response = client.get(url, params=params, headers=headers, timeout=10)
    except requests.RequestException as exc:
        raise ValueError("设备列表请求异常：%s" % type(exc).__name__) from exc
    if response.status_code != 200:
        raise ValueError("设备列表请求异常：HTTP %d" % response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ValueError("设备列表响应无效") from exc
    if not isinstance(payload, dict) or payload.get("code") != 1 or not isinstance(payload.get("data"), list):
        raise ValueError("设备列表请求失败")
    if any(not isinstance(item, dict) for item in payload["data"]):
        raise ValueError("设备列表响应无效")
    return payload["data"]


def bind_virtual_device(app_token, userid, device_mac, device_id, client=requests):
    """Create the inactive Mi Band 5 NFC record used by toolbox."""
    url = "https://api-mifit-cn.huami.com/v1/device/binds.json"
    now = int(time.time())
    data = {
        "app_time": now, "code": "0", "activeStatus": "0", "bind_timezone": "32",
        "device_type": "0", "crcedUserId": "0", "userid": userid, "device": "android_29",
        "deviceid": device_id, "enableMultiDevice": "true", "mac": device_mac,
        "productVersion": "256", "brandType": "-1", "productId": "61", "device_source": "58",
        "brand": "XiaoMi", "fw_version": "V1.0.0.04", "hardwareVersion": "V0.44.131.18",
        "soft_version": "6.13.1", "sys_model": "Xiaomi 10 Pro", "sys_version": "Android_35",
        "v": "2.0", "lang": "zh_CN", "channel": "Normal", "country": "CN",
        "timezone": "Asia/Shanghai", "cv": "50813_6.14.0",
    }
    headers = {"apptoken": app_token, "User-Agent": "MiFit6.14.0 (2211133C; Android 15; Density/2.75)"}
    try:
        response = client.post(url, data=data, headers=headers, timeout=10)
    except requests.RequestException as exc:
        raise ValueError("自动绑定请求异常：%s" % type(exc).__name__) from exc
    if response.status_code != 200:
        raise ValueError("自动绑定请求异常：HTTP %d" % response.status_code)
    try:
        payload = response.json()
    except ValueError as exc:
        raise ValueError("自动绑定响应无效") from exc
    if not isinstance(payload, dict) or payload.get("code") != 1:
        raise ValueError("自动绑定失败")




def bind_once(token, user_id, cache, save, client=requests, allow_create=True):
    before = get_device_list(token, user_id, client=client)
    before_ids = {str(item["deviceid"]).replace(":", "").upper() for item in before if item.get("deviceid")}
    if len(before_ids) != len(before):
        raise ValueError("Cannot identify every existing device; no binding attempted")
    trial = cache.get("virtual_binding_trial")
    if trial is None:
        if not allow_create:
            raise ValueError("Verification only: no trial metadata; no binding allowed")
        mac_raw = secrets.token_hex(6).upper()
        trial = {"device_id": secrets.token_hex(8).upper(),
                 "mac": ":".join(mac_raw[i:i+2] for i in range(0, 12, 2))}
        cache["virtual_binding_trial"] = trial
    new_id = trial["device_id"]
    if "before_ids" not in trial:
        trial["before_ids"] = sorted(before_ids)
        trial["previous_bound_device_id"] = cache.get("bound_device_id")
    expected = set(trial["before_ids"])
    if new_id not in before_ids:
        if not allow_create:
            raise ValueError("Verification only: trial record missing; no binding allowed")
        if trial.get("attempted"):
            raise ValueError("Previous trial not visible; no automatic repeat binding")
        trial["attempted"] = True
        save()
        bind_virtual_device(token, user_id, trial["mac"], new_id, client=client)
        after = get_device_list(token, user_id, client=client)
        after_ids = {str(item["deviceid"]).replace(":", "").upper() for item in after if item.get("deviceid")}
    else:
        after_ids = before_ids
    if new_id not in after_ids or not expected.issubset(after_ids):
        raise ValueError("Binding verification failed; upload device unchanged")
    trial["verified"] = True
    cache["bound_device_id"] = new_id
    save()
    print(json.dumps({"virtual_record_verified": True,
                      "previous_device_count": len(expected),
                      "current_device_count": len(after_ids),
                      "all_previous_devices_preserved": True,
                      "upload_device_changed_to_trial": True}))


def execute_trial(allow_create=False):
    config = json.loads(os.environ["CONFIG"])
    main.aes_key = os.environ["AES_KEY"].encode("utf-8")
    main.user_tokens = main.prepare_user_tokens()
    runner = main.MiMotionRunner(config["USER"], config["PWD"])
    token = runner.login()
    if not token or not runner.user_id:
        raise ValueError("Authentication failed")
    try:
        bind_once(token, runner.user_id, main.user_tokens[runner.user], main.persist_user_tokens,
                  allow_create=allow_create)
    finally:
        main.persist_user_tokens()


if __name__ == "__main__":
    try:
        if sys.argv[1:] != ["--verify-only"]:
            raise ValueError("This completed trial now permits --verify-only; creating another device is disabled")
        execute_trial(allow_create=False)
    except Exception as exc:
        # Never print response bodies, URLs with tokens, device IDs, or credentials.
        print("VIRTUAL_BINDING_TRIAL_FAILED:", type(exc).__name__)
        if isinstance(exc, ValueError):
            print(str(exc))
        raise SystemExit(1)

