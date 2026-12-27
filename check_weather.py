import json, os, time, requests

LAT, LON = "34.81", "-87.64"
TOPIC = os.environ["NTFY_TOPIC"]
NTFY_URL = "https://ntfy.sh/" + TOPIC
NWS_URL = "https://api.weather.gov/alerts/active?point=" + LAT + "," + LON
OM_URL = (
    "https://api.open-meteo.com/v1/forecast?latitude=" + LAT
    + "&longitude=" + LON
    + "&current=temperature_2m&hourly=temperature_2m"
    + "&past_hours=6&forecast_hours=1&temperature_unit=fahrenheit"
)

HEADERS = {
    "User-Agent": "EastFlorenceBackupGuard/1.0",
    "Accept": "application/geo+json",
}
STATE_FILE = "state.json"

if os.path.exists(STATE_FILE):
    with open(STATE_FILE, "r") as f:
        state = json.load(f)
else:
    state = {"tornado_ids": [], "last_freeze_alert": 0}

now = time.time()


def send_alert(title, msg, priority="urgent", tags="warning"):
    requests.post(
        NTFY_URL,
        data=msg.encode("utf-8"),
        headers={"Title": title, "Priority": priority, "Tags": tags},
        timeout=10,
    )


# 1. Check NWS for confirmed tornado touchdowns in East Florence
nws_res = requests.get(NWS_URL, headers=HEADERS, timeout=10)
nws_res.raise_for_status()
features = nws_res.json().get("features", [])

for feat in features:
    props = feat.get("properties", {})
    aid = props.get("id")
    if props.get("event") == "Tornado Warning" and aid not in state["tornado_ids"]:
        params = props.get("parameters", {})
        det = params.get("tornadoDetection", [""])[0]
        cert = props.get("certainty", "")
        desc = props.get("description", "").lower()
        if det == "OBSERVED" or cert == "Observed" or "confirmed tornado" in desc:
            send_alert(
                "BACKUP: CONFIRMED TORNADO IN EAST FLORENCE",
                "Take shelter now! " + props.get("headline", ""),
                priority="max",
                tags="rotating_light,tornado",
            )
            state["tornado_ids"].append(aid)

# 2. Early-Warning Pipe Freeze Check (Uninsulated House Buffer)
om_res = requests.get(OM_URL, timeout=10)
om_res.raise_for_status()
data = om_res.json()

curr = data["current"]["temperature_2m"]
past = list(reversed(data["hourly"]["temperature_2m"][:-1]))

freeze_load = 0.0
hrs = 0
for t in past:
    if t <= 32.0:
        hrs += 1
        freeze_load += 32.0 - t
    else:
        break

if curr < 32.0:
    freeze_load += 32.0 - curr

FREEZE_LOAD_THRESHOLD = 8.0  # Early warning: 30°F for 4h, 28°F for 2h, etc.
MAX_FREEZE_HOURS = 4         # Safety cap: 32°F for 4 steady hours
IMMEDIATE_TEMP = 24.0        # Immediate alert at or below 24°F

if now - state["last_freeze_alert"] >= 14400:
    if curr <= IMMEDIATE_TEMP:
        send_alert(
            "BACKUP: CRITICAL Rapid Pipe Freeze Warning",
            f"Temp dropped to {curr}°F! Drip faucets immediately.",
            priority="urgent",
            tags="snowflake",
        )
        state["last_freeze_alert"] = now
    elif freeze_load >= FREEZE_LOAD_THRESHOLD or (curr <= 32.0 and hrs >= MAX_FREEZE_HOURS):
        send_alert(
            "BACKUP: Early Pipe Freeze Warning (No Insulation)",
            f"Freeze threshold reached ({hrs}h <= 32°F, Load: {freeze_load:.1f}/8, now {curr}°F). Drip faucets now.",
            priority="urgent",
            tags="snowflake",
        )
        state["last_freeze_alert"] = now

state["tornado_ids"] = state["tornado_ids"][-20:]
with open(STATE_FILE, "w") as f:
    json.dump(state, f)

print(f"OK — Temp: {curr}°F | Freezing hrs: {hrs}/4 | Freeze Load: {freeze_load:.1f}/8 | NWS features checked: {len(features)}")
