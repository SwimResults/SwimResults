#!/usr/bin/env python3
"""Full run of a meeting day against the local stack or the dev server: import a start list, live timing, look at a
result list before importing it, import it, correct a result, line-up, times of a heat, access of other meetings.

    SR_RUN_API=http://localhost:8090 SR_RUN_TOKEN=... SR_RUN_MEETING=CLD26T python3 dev/full-run.py

The token is the access token of a manager of the meeting (valid for a few minutes, a run takes about one). The meeting
must exist and needs an import setting (made by an admin). Everything in it is invented; what the run writes stays in
the meeting, so only use a test meeting. A second run on the same meeting works too. Refuses production.
"""
import datetime, json, os, sys, time, urllib.error, urllib.request, uuid

API = os.environ["SR_RUN_API"].rstrip("/")
TOKEN = os.environ["SR_RUN_TOKEN"]
MEET = os.environ["SR_RUN_MEETING"]
if "//api.swimresults.de" in API:
    sys.exit("not against production")
failed = 0


def call(method, path, body=None, token=TOKEN, form=None):
    headers = {"User-Agent": "swimresults-full-run"}
    data = None
    if token:
        headers["Authorization"] = "Bearer " + token
    if form is not None:
        boundary, parts = uuid.uuid4().hex, b""
        for name, value in form:
            extra = '; filename="run.lef"\r\nContent-Type: application/xml' if name == "file" else ""
            parts += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"{extra}\r\n\r\n{value}\r\n'.encode()
        data = parts + f"--{boundary}--\r\n".encode()
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, data, headers, method=method), timeout=60) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw.decode(errors="replace")


def check(name, ok, info=""):
    global failed
    failed += not ok
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  -> {str(info)[:300]}"), flush=True)


# --- the invented meeting -------------------------------------------------------------------------------------------
NAMES = ["Albrecht", "Opitz", "Conrad", "Quandt", "Dittrich", "Reuter", "Fiedler", "Thalheim"]
CLUBS = ["Testverein Nord", "Testverein Süd"]
CORRECTED = 4  # lane of event 2 whose time the result list corrects


def clock(ms):
    return "%02d:%02d:%02d.%02d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000 // 10)


def swim_ms(event, lane):
    return 60000 + event * 1000 + lane * 310


def lenex(results):
    day = datetime.date.today()
    sessions, athletes = "", {c: "" for c in CLUBS}
    for ev in (1, 2):
        order = sorted(range(1, 9), key=lambda l: swim_ms(ev, l))
        ranks = "".join(f'<RANKING place="{p}" resultid="{ev * 100 + l}" />' for p, l in enumerate(order, 1)) if results else ""
        sessions += (f'<EVENT eventid="{ev}" number="{ev}" gender="F" round="TIM" order="{ev}"><SWIMSTYLE stroke="{["FREE", "BACK"][ev - 1]}" '
                     f'relaycount="1" distance="100" /><HEATS><HEAT heatid="{ev}" number="1" daytime="{9 + ev:02d}:30" /></HEATS>'
                     f'<AGEGROUPS><AGEGROUP agegroupid="{ev}" agemin="-1" agemax="-1" name="Offene Wertung"><RANKINGS>{ranks}</RANKINGS>'
                     '</AGEGROUP></AGEGROUPS></EVENT>')
    for lane, name in enumerate(NAMES, 1):
        entries = res = ""
        for ev in (1, 2):
            entries += f'<ENTRY eventid="{ev}" heatid="{ev}" lane="{lane}" entrytime="{clock(swim_ms(ev, lane) + 500)}" />'
            if results:
                t = swim_ms(ev, lane)
                res += (f'<RESULT resultid="{ev * 100 + lane}" eventid="{ev}" heatid="{ev}" lane="{lane}" swimtime="{clock(t)}" points="{700 - lane}">'
                        f'<SPLITS><SPLIT distance="50" swimtime="{clock(t // 2)}" /></SPLITS></RESULT>')
        athletes[CLUBS[lane % 2]] += (f'<ATHLETE athleteid="{lane}" lastname="{name}" firstname="Testa" birthdate="2009-01-01" gender="F" '
                                      f'license="{990000 + lane}"><ENTRIES>{entries}</ENTRIES><RESULTS>{res}</RESULTS></ATHLETE>')
    clubs = "".join(f'<CLUB name="{c}" nation="GER" code="{9981 + i}"><ATHLETES>{athletes[c]}</ATHLETES></CLUB>' for i, c in enumerate(CLUBS))
    return ('<?xml version="1.0" encoding="UTF-8"?><LENEX version="3.0"><CONSTRUCTOR name="Test" version="1"><CONTACT name="Test" '
            'email="test@example.org" /></CONSTRUCTOR><MEETS><MEET city="Musterstadt" course="LCM" name="Test" nation="GER">'
            f'<AGEDATE type="YEAR" value="{day.year}-01-01" /><SESSIONS><SESSION number="1" date="{day}" daytime="10:30"><EVENTS>{sessions}'
            f'</EVENTS></SESSION></SESSIONS><CLUBS>{clubs}</CLUBS></MEET></MEETS></LENEX>')


def form(content):
    features = ["event", "age_group", "heat", "start", "result", "disqualification"]
    return [("meeting", MEET), ("file_extension", "LEF")] + [("features", f) for f in features] + [("file", content)]


def starts(event):
    # the event list may be cached for a few seconds: ask every start itself
    found = [s for s in call("GET", f"/start/v1/start/meet/{MEET}/event/{event}")[1] or []]
    return {s["lane"]: call("GET", "/start/v1/start/" + s["_id"])[1] for s in found if s.get("lane")}


def final(start):
    by_type = {r["result_type"]: r["time"] for r in start.get("results") or [] if r["result_type"] in ("result_list", "livetiming_result")}
    return (by_type.get("result_list") or by_type.get("livetiming_result") or 0) // 1_000_000


def place(start):
    ranks = start.get("ranks") or []
    return ranks[0].get("rank") if ranks else start.get("rank")


def wait(ok, seconds=60):
    end = time.time() + seconds
    while time.time() < end:
        if ok():
            return True
        time.sleep(1.5)
    return False


# --- the run --------------------------------------------------------------------------------------------------------
for svc in ("meeting", "start", "athlete", "user", "import"):
    s, b = call("GET", f"/{svc}/v1/actuator", token=None)
    check(f"{svc} service runs", s == 200, b)
s, meeting = call("GET", f"/meeting/v1/meeting/meet/{MEET}", token=None)
check("meeting exists", s == 200, meeting)

s, b = call("POST", "/import/v1/file", form=form(lenex(False)))
check("start list: import accepted", s == 200, (s, b))
check("start list: 8 starts in both events", wait(lambda: len(starts(1)) == 8 and len(starts(2)) == 8), (len(starts(1)), len(starts(2))))
wait(lambda: call("POST", "/import/v1/file/preview", form=form(lenex(False)))[0] != 409)

for lane, st in starts(2).items():  # a second run begins without results
    if final(st):
        call("DELETE", f"/start/v1/start/meet/{MEET}/start/{st['_id']}/result")

alge = f"/import/v1/alge/meet/{MEET}"
s, b = call("POST", alge, {"password": "", "action": "START", "event": 2, "heat": 1})
check("live timing: heat started", s == 200, (s, b))
for lane in range(1, 9):
    t = swim_ms(2, lane) + (320 if lane == CORRECTED else 0)
    s1, b1 = call("POST", alge, {"password": "", "action": "time", "event": 2, "heat": 1, "lane": lane, "meter": 50, "time": t * 5})
    s, b = call("POST", alge, {"password": "", "action": "time", "event": 2, "heat": 1, "lane": lane, "meter": 100, "time": t * 10, "finished": "yes"})
    if s != 200 or s1 != 200:
        check(f"live timing: lane {lane}", False, (s1, b1, s, b))
s, b = call("POST", alge, {"password": "", "action": "time", "event": 2, "heat": 1, "lane": 9, "meter": 100, "time": 600000, "finished": "yes"})
check("live timing: lane without a swimmer is refused with 422", s == 422, (s, b))
s, b = call("POST", alge, {"password": "", "action": "STOP", "event": 2, "heat": 1, "age": 30000})
check("live timing: heat finished, sent 30 s later", s == 200, (s, b))
want = {l: swim_ms(2, l) + (320 if l == CORRECTED else 0) for l in range(1, 9)}
check("live timing: all 8 times arrived", {l: final(x) for l, x in starts(2).items()} == want, {l: final(x) for l, x in starts(2).items()})
heat = next(iter(starts(2).values()))["heat"]
s, h = call("GET", "/start/v1/heat/" + heat["_id"])
age = (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(h["finished_at"].replace("Z", "+00:00"))).total_seconds()
check("live timing: end of the heat is about 30 s ago", 25 < age < 60, age)
s, b = call("GET", f"/start/v1/live/meet/{MEET}", token=None)
check("live status answers", s == 200, (s, b))

s, p = call("POST", "/import/v1/file/preview", form=form(lenex(True)))
ok = s == 200 and not p["failed"]
check("result list: preview", ok, (s, p))
if ok:
    row = [x for e in p["events"] if e["number"] == 2 for x in e["starts"] if x["lane"] == CORRECTED]
    check("result list: preview shows the corrected time", bool(row) and any("time" in c["field"] or c["old"] for c in row[0]["changes"]), row)
    check("result list: preview changed nothing", final(starts(2)[CORRECTED]) == want[CORRECTED])
s, b = call("POST", "/import/v1/file", form=form(lenex(True)))
check("result list: import accepted", s == 200, (s, b))
right = {l: swim_ms(2, l) for l in range(1, 9)}
check("result list: times and places are right", wait(lambda: {l: (final(x), place(x)) for l, x in starts(2).items()} == {l: (right[l], l) for l in right}),
      {l: (final(x), place(x)) for l, x in starts(2).items()})
last = [None]


def quiet():
    last[0] = call("POST", "/import/v1/file/preview", form=form(lenex(True)))
    return last[0][0] == 200


wait(quiet)
s, p = last[0]
check("result list: a second preview has no changes", s == 200 and not any(e["starts"] for e in p["events"]), (s, p))

now = starts(2)
path = f"/start/v1/start/meet/{MEET}/start/"
s, b = call("PUT", path + now[5]["_id"] + "/result", {"time": (right[1] - 100) * 1_000_000})
check("correct: lane 5 gets the fastest time", s == 200 and b["places"] == "recalculated", (s, b))
now = starts(2)
check("correct: places follow", [place(now[l]) for l in (5, 1, 2, 3, 4, 6)] == [1, 2, 3, 4, 5, 6], {l: place(x) for l, x in now.items()})
s, b = call("POST", path + now[5]["_id"] + "/result/move", {"to": now[1]["_id"]})
check("correct: moving to a lane with a result needs a swap (409)", s == 409, (s, b))
s, b = call("POST", path + now[5]["_id"] + "/result/move", {"to": now[1]["_id"], "swap": True})
now = starts(2)
check("correct: swapped", s == 200 and (final(now[1]), final(now[5])) == (right[1] - 100, right[1]), (s, b))

s, b = call("POST", f"/start/v1/heat/{heat['_id']}/time", {"time": h["finished_at"], "type": "start_delay_estimation"})
check("heat: expected start changed", s == 200, (s, b))
s, b = call("POST", f"/start/v1/heat/{heat['_id']}/time", {"time": h["finished_at"], "type": "nonsense"})
check("heat: unknown type is refused (400)", s == 400, (s, b))

entries = [{"lane": 9 - l, "athlete": x["athlete"]} for l, x in starts(1).items()]
s, b = call("PUT", f"/start/v1/start/meet/{MEET}/event/1/heat/1/lineup", {"starts": entries})
print("info  line-up of event 1 with swapped lanes:", s, "" if s == 200 else str(b)[:200])

for name, method, url, body in (
        ("start of another meeting", "PUT", f"/start/v1/start/meet/OTHER99/start/{now[1]['_id']}/result", {"time": 1}),
        ("live timing of another meeting", "POST", "/import/v1/alge/meet/OTHER99", {"password": "", "action": "PING"}),
        ("all starts", "GET", "/start/v1/start", None)):
    s, b = call(method, url, body)
    check(f"access: {name} is refused (403)", s == 403, (s, b))
s, b = call("PUT", path + now[1]["_id"] + "/result", {"time": 1}, token=None)
check("access: correcting without login is refused (401)", s == 401, (s, b))

print("\nall fine" if not failed else f"\n{failed} FAILED")
sys.exit(bool(failed))
