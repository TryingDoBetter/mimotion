"""Read-only device diagnostics; never submit steps or bind/unbind devices."""
import json
import os
import time

import requests
import main


def inspect_devices():
    config = json.loads(os.environ["CONFIG"])
    main.aes_key = os.environ["AES_KEY"].encode("utf-8")
    main.user_tokens = main.prepare_user_tokens()
    runner = main.MiMotionRunner(config["USER"], config["PWD"])
    token = runner.login()
    user_id = runner.user_id
    if not token or not user_id:
        raise ValueError("Authentication failed")
    main.persist_user_tokens()
    print("AUTHENTICATED_DEVICE_QUERY; no step submission or device mutation")
    now = int(time.time())
    headers = {"apptoken": token, "User-Agent": "MiFit6.14.0 (2211133C; Android 15; Density/2.75)"}
    queries = [
        ("lists", "https://api-mifit-cn.huami.com/v1/device/lists.json", {
            "t": now, "callid": now, "userid": user_id, "device": "android_35",
            "device_type": "android_phone", "enableMultiDevice": "false", "v": "2.0",
            "lang": "zh_CN", "channel": "Normal", "country": "CN",
            "timezone": "Asia/Shanghai", "cv": "50813_6.14.0",
        }, "data"),
    ]
    for name, url, params, field in queries:
        try:
            response = requests.get(url, params=params, headers=headers, timeout=15)
        except requests.RequestException as exc:
            print(json.dumps({"endpoint": name, "request_error": type(exc).__name__}))
            continue
        result = {"endpoint": name, "http_status": response.status_code}
        if response.status_code != 200:
            print(json.dumps(result))
            continue
        try:
            payload = response.json()
        except ValueError:
            result["invalid_json"] = True
            print(json.dumps(result))
            continue
        if not isinstance(payload, dict):
            raise ValueError("Unexpected response structure")
        result["code"] = payload.get("code")
        result["result"] = payload.get("result")
        items = payload.get(field)
        result["list_field_present"] = isinstance(items, list)
        if isinstance(items, list):
            result["device_count"] = len(items)
            trial = main.user_tokens.get(runner.user, {}).get("virtual_binding_trial")
            if trial:
                current_ids = {str(item["deviceid"]).replace(":", "").upper()
                               for item in items if isinstance(item, dict) and item.get("deviceid")}
                previous_ids = set(trial.get("before_ids", []))
                result["trial"] = {"attempted": bool(trial.get("attempted")),
                                   "previous_count": len(previous_ids),
                                   "previous_records_preserved": previous_ids.issubset(current_ids),
                                   "trial_record_visible": trial.get("device_id") in current_ids,
                                   "upload_using_trial": main.user_tokens[runner.user].get("bound_device_id") == trial.get("device_id")}
            result["devices"] = [{"type": item.get("deviceType", item.get("type", item.get("device_type"))),
                                  "product_id": item.get("productId"),
                                  "product_name": item.get("productName"),
                                  "active_status": item.get("activeStatus"),
                                  "binding_status": item.get("binding_status"),
                                  "status": item.get("status"),
                                  "device_source": item.get("device_source"),
                                  "fields": sorted(item.keys()),
                                  "has_device_id": bool(item.get("deviceId") or item.get("deviceid") or item.get("mac"))}
                                 for item in items if isinstance(item, dict)]
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        inspect_devices()
    except Exception as exc:
        # No exception URL, credential or full account response in public logs.
        print("READ_ONLY_DIAGNOSTIC_FAILED:", type(exc).__name__)
        raise SystemExit(1)