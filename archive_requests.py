"""Read owner-authored requests only. No wiki writes to the request page."""
import json
import re
import time
from bot import SOURCE
from publication import require

OWNER = SOURCE.split(":", 1)[1]
OWNER_ID = 530840
QUEUE = "کاربر:" + OWNER + "/HRBot-archive.json"
TTL = 7 * 86400


def requests_for(wiki, now=None):
    data = wiki.call(titles=QUEUE, prop="revisions", rvslots="main",
                     rvprop="ids|user|userid|content", rvlimit=1)
    page, = data["query"]["pages"]
    require(page["title"] == QUEUE, "Wrong request page")
    if "missing" in page:
        return {}
    rev = page["revisions"][0]
    if rev.get("user") != OWNER or rev.get("userid") != OWNER_ID or "userhidden" in rev:
        print("Ignoring non-owner archive requests")
        return {}
    obj = json.loads(rev["slots"]["main"]["content"])
    require(isinstance(obj, dict) and obj.get("version") == 1 and
            isinstance(obj.get("requests"), list), "Invalid request page")
    now = int(time.time()) if now is None else now
    result = {}
    for item in obj["requests"]:
        if not isinstance(item, dict):
            continue
        key, stamp = item.get("key"), item.get("at")
        if (isinstance(key, str) and re.fullmatch("[a-f0-9]{64}",key)
                and type(stamp) is int and now-TTL < stamp <= now):
            result[key] = stamp
    return result
