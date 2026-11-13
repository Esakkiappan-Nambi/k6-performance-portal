import subprocess, time, os, json, threading

script = '''
import http from 'k6/http';
import { sleep } from 'k6';
export const options = { vus: 2, duration: '3s' };
export default function() {
    let r = http.get('http://127.0.0.1:8000/docs');
    sleep(0.4);
}
'''
with open('test_tail_verify.js', 'w') as f:
    f.write(script)

ndjson = 'test_verify.ndjson'
if os.path.exists(ndjson):
    os.remove(ndjson)

telemetry = {'total_requests': 0, 'throughput': 0.0, 'avg_rt': 0.0, 'vus': 0}
stop_event = threading.Event()

def tail_telemetry():
    for _ in range(20):
        if os.path.exists(ndjson) or stop_event.is_set():
            break
        time.sleep(0.1)
    if not os.path.exists(ndjson):
        return
    with open(ndjson, 'r', encoding='utf-8', errors='ignore') as f:
        durations = []
        start_ts = time.time()
        while not stop_event.is_set():
            line = f.readline()
            if not line:
                time.sleep(0.1)
                continue
            try:
                obj = json.loads(line)
                if obj.get('type') == 'Point':
                    m = obj.get('metric')
                    v = obj.get('data', {}).get('value', 0)
                    if m == 'http_req_duration':
                        durations.append(float(v))
                        telemetry['avg_rt'] = round(sum(durations)/len(durations), 1)
                    elif m == 'http_reqs':
                        telemetry['total_requests'] += int(v)
                        elapsed = max(0.5, time.time() - start_ts)
                        telemetry['throughput'] = round(telemetry['total_requests'] / elapsed, 1)
                    elif m == 'vus':
                        telemetry['vus'] = int(v)
            except Exception:
                pass

th = threading.Thread(target=tail_telemetry, daemon=True)
th.start()

proc = subprocess.Popen(['k6', 'run', '--out', f'json={ndjson}', 'test_tail_verify.js'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

for step in range(6):
    time.sleep(0.5)
    print(f"At {step*0.5 + 0.5:.1f}s: reqs={telemetry['total_requests']} tps={telemetry['throughput']} avg_rt={telemetry['avg_rt']} vus={telemetry['vus']}")

proc.wait()
stop_event.set()
th.join(timeout=1)
print("Done! Final:", telemetry)

# Clean up
for f in ['test_tail_verify.js', ndjson, 'test_cr.js', 'test_stream.json', 'test_api.js']:
    if os.path.exists(f):
        try: os.remove(f)
        except: pass
