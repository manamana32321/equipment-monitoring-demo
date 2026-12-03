# 설비 스펙 SSOT (용수 현장 스펙 기반)
# 이 파일 하나가 시뮬레이터 + Prometheus 규칙 + Grafana 대시보드의 원천.
# normal=(lo,hi) 정상범위. warn/alarm = 상한 임계(이상이면 경고/알람).
# warn_low/alarm_low = 하한 임계(이하면 경고/알람). warn_high = 상한 경고.
# fault: 데모용 고장주입 키("pressure"|"temperature"|"lowflow")가 밀어올리/내릴 센서.
# stop: True 센서가 0이면 "정지"로 판단.
# locations: 설비별 가짜 위치(층·베이·챔버). 알람 문구와 대시보드에 표시. count 개수와 맞출 것.
# TODO(용수): "임시" 표기된 값은 실제값 받으면 교체.

SPEC = {
    "burnwet": {
        "label": "번(BURNWET)",
        "count": 3,
        "locations": ["2층 10베이 A챔버", "2층 10베이 B챔버", "2층 12베이 A챔버"],  # 가짜 위치 (설비 순서대로)
        "sensors": {
            "inlet_pressure_torr":   {"disp": "인렛 압력",   "unit": "torr",    "normal": (750, 765), "warn": 770, "alarm": 790, "fault": "pressure"},
            "chamber_pressure_torr": {"disp": "챔버 압력",   "unit": "torr",    "normal": (750, 757), "warn": 758, "alarm": 759.5},
            "wettank_temp_celsius":  {"disp": "웻탱크 온도", "unit": "celsius", "normal": (10, 60),  "warn": 65,  "alarm": 70, "fault": "temperature"},
            "exhaust_temp_celsius":  {"disp": "이그저스트 온도", "unit": "celsius", "normal": (10, 34), "warn": 35, "alarm": 40},
            "lng_flow_lpm":          {"disp": "LNG 유량",    "unit": "lpm",     "normal": (115, 125), "stop": True},
        },
    },
    "iforest": {
        "label": "번-아이포레스트",
        "count": 1,
        "locations": ["2층 14베이 A챔버"],  # 가짜 위치 (설비 순서대로)
        "sensors": {
            "chamber_pressure_torr":    {"disp": "챔버 압력",     "unit": "torr", "normal": (750, 757), "warn": 758, "alarm": 759.5, "fault": "pressure"},
            "cir_water_pressure_kpa":   {"disp": "순환수 압력",   "unit": "kpa",  "normal": (170, 230), "warn_low": 160, "warn_high": 235, "fault": "lowflow"},
            "quencher_flow_lpm":        {"disp": "퀜처수 유량",   "unit": "lpm",  "normal": (13, 24),  "warn_low": 12.0, "alarm_low": 8.0, "warn_high": 25.0},
            "cw_flow_lpm":              {"disp": "CW 유량",       "unit": "lpm",  "normal": (4, 10),   "warn_low": 3.0},
            "lng_flow_lpm":             {"disp": "LNG 유량",      "unit": "lpm",  "normal": (115, 125), "stop": True},
        },
    },
    "hestia": {
        "label": "번-헤스티아",
        "count": 1,
        "locations": ["2층 14베이 B챔버"],  # 가짜 위치 (설비 순서대로)
        "sensors": {
            "chamber_pressure_torr": {"disp": "챔버 압력", "unit": "torr", "normal": (750, 757), "warn": 758, "alarm": 759.5, "fault": "pressure"},
            "bcw_liter":             {"disp": "BCW 수량",  "unit": "liter", "normal": (3968, 3999)},
            "drain_count":           {"disp": "드레인 횟수", "unit": "count", "counter": True},
            "lng_flow_lpm":          {"disp": "LNG 유량",  "unit": "lpm",  "normal": (115, 125), "stop": True},
        },
    },
    "dry_dp": {
        "label": "드라이-DP",
        "count": 2,
        "locations": ["1층 03베이 1챔버", "1층 03베이 2챔버"],  # 가짜 위치 (설비 순서대로)
        "sensors": {
            "inlet_pressure_torr":  {"disp": "IN.P",    "unit": "torr",    "normal": (750, 790), "warn": 800, "alarm": 860, "fault": "pressure"},
            "exhaust_pressure_torr": {"disp": "EX.P",   "unit": "torr",    "normal": (752, 757), "warn": 758, "alarm": 759},
            "inlet_temp_celsius":   {"disp": "IN.T",    "unit": "celsius", "normal": (10, 110), "warn": 120, "alarm": 140, "fault": "temperature"},
            "outlet_temp_celsius":  {"disp": "OU.T",    "unit": "celsius", "normal": (10, 45),  "warn": 50,  "alarm": 60},
            "heater_temp_celsius":  {"disp": "Heater",  "unit": "celsius", "normal": (78, 82),  "warn": 90},
            "out_gas_ppm":          {"disp": "OUT.Gas", "unit": "ppm",     "normal": (0, 4),    "warn": 5},
        },
    },
    "dry": {
        "label": "드라이",
        "count": 2,
        "locations": ["1층 05베이 1챔버", "1층 05베이 2챔버"],  # 가짜 위치 (설비 순서대로)
        "sensors": {
            "inlet_pressure_torr":  {"disp": "IN.P",  "unit": "torr",    "normal": (750, 790), "warn": 860, "alarm": 960, "fault": "pressure"},
            "exhaust_pressure_torr": {"disp": "EX.P", "unit": "torr",    "normal": (752, 757), "warn": 758, "alarm": 759},
            "inlet_temp_celsius":   {"disp": "IN.T",  "unit": "celsius", "normal": (10, 110)},
            "outlet_temp_celsius":  {"disp": "OU.T",  "unit": "celsius", "normal": (10, 45), "warn": 60, "alarm": 80, "fault": "temperature"},
        },
    },
}
