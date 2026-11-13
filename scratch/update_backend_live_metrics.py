with open('Backend/main.py', 'r', encoding='utf-8') as f:
    text = f.read().replace('\r\n', '\n')

old_live_setup = """        live_telemetry[test_run_id] = {
            "id": test_run_id,
            "test_name": test_obj.test_name if test_obj else "Scenario",
            "status": "running",
            "output": "",
            "throughput": 0.0,
            "avg_response_time": 0.0,
            "min_response_time": 0.0,
            "max_response_time": 0.0,
            "p90": 0.0,
            "p95": 0.0,
            "error_rate": 0.0,
            "total_requests": 0,
            "failed_requests": 0,
            "passed_checks": 0,
            "active_vus": test_obj.users if test_obj else 1,
            "started_at": datetime.now(timezone.utc).isoformat()
        }

        def on_started(proc):
            running_processes[test_run_id] = proc
            running_processes[f"test_{test_id}"] = proc

        def on_chunk(line):
            data = live_telemetry.get(test_run_id)
            if not data:
                return
            data["output"] += line
            # Parse real-time k6 output
            m_reqs = re.search(
                r'http_reqs[.]*:\s*(\d+)\s+(\d+(?:\.\d+)?)/s',
                line,
            )
            if m_reqs:
                data["total_requests"] = int(m_reqs.group(1))
                data["throughput"] = float(m_reqs.group(2))
            duration_line = re.search(
                r"http_req_duration[.]*:\s*(.*)",
                line,
            )
            if duration_line:
                duration_values = dict(
                    (name, (float(value), unit))
                    for name, value, unit in re.findall(
                        r"\\b(avg|p\\(90\\)|p\\(95\\))="
                        r"(\\d+(?:\\.\\d+)?)(ms|s)\\b",
                        duration_line.group(1),
                    )
                )
                if {"avg", P90_METRIC, P95_METRIC} <= duration_values.keys():
                    data["avg_response_time"] = duration_values["avg"][0]
                    data["p90"] = duration_values[P90_METRIC][0]
                    data["p95"] = duration_values[P95_METRIC][0]
            m_vus = re.search(r'(\\d+)/(\\d+)\\s+VUs', line)
            if m_vus:
                data["active_vus"] = int(m_vus.group(1))
            m_fail = re.search(r'http_req_failed\\.*:\\s*([\\d\\.]+)%', line)
            if m_fail:
                data["error_rate"] = float(m_fail.group(1))
            m_checks = re.search(r'checks\\.*:\\s*([\\d\\.]+)%\\s*✓\\s*(\\d+)\\s*✗\\s*(\\d+)', line)
            if m_checks:
                data["passed_checks"] = int(m_checks.group(2))
                data["failed_requests"] = int(m_checks.group(3))"""

new_live_setup = """        live_telemetry[test_run_id] = {
            "id": test_run_id,
            "test_name": test_obj.test_name if test_obj else "Scenario",
            "status": "running",
            "output": "",
            "throughput": 0.0,
            "avg_response_time": 0.0,
            "min_response_time": 0.0,
            "max_response_time": 0.0,
            "p90": 0.0,
            "p95": 0.0,
            "error_rate": 0.0,
            "total_requests": 0,
            "failed_requests": 0,
            "passed_checks": 0,
            "active_vus": test_obj.users if test_obj else 1,
            "started_at": datetime.now(timezone.utc).isoformat(),
            "_start_ts": time.time(),
            "_durations": [],
        }

        def on_started(proc):
            running_processes[test_run_id] = proc
            running_processes[f"test_{test_id}"] = proc

        def on_chunk(line):
            data = live_telemetry.get(test_run_id)
            if not data:
                return
            data["output"] += line

            # 1. High-frequency per-request real-time telemetry from k6 script
            if "__K6_RT__:" in line:
                try:
                    payload_str = line.split("__K6_RT__:", 1)[1].strip()
                    if "}" in payload_str:
                        payload_str = payload_str[:payload_str.rfind("}") + 1]
                    rt_info = json.loads(payload_str)
                    dur = float(rt_info.get("duration", 0.0))
                    failed = bool(rt_info.get("failed", False))

                    data["total_requests"] = data.get("total_requests", 0) + 1
                    if failed:
                        data["failed_requests"] = data.get("failed_requests", 0) + 1
                    else:
                        data["passed_checks"] = data.get("passed_checks", 0) + 1

                    durations = data.setdefault("_durations", [])
                    durations.append(dur)
                    if len(durations) > 1000:
                        durations.pop(0)

                    min_rt = data.get("min_response_time", 0.0)
                    data["min_response_time"] = round(min(min_rt, dur) if min_rt > 0 else dur, 2)
                    data["max_response_time"] = round(max(data.get("max_response_time", 0.0), dur), 2)
                    data["avg_response_time"] = round(sum(durations) / len(durations), 2)

                    sorted_dur = sorted(durations)
                    p90_idx = int(len(sorted_dur) * 0.90)
                    p95_idx = int(len(sorted_dur) * 0.95)
                    data["p90"] = round(sorted_dur[min(p90_idx, len(sorted_dur) - 1)], 2)
                    data["p95"] = round(sorted_dur[min(p95_idx, len(sorted_dur) - 1)], 2)

                    tot = data["total_requests"]
                    fails = data["failed_requests"]
                    data["error_rate"] = round((fails / tot) * 100, 2) if tot > 0 else 0.0

                    elapsed = max(0.5, time.time() - data.get("_start_ts", time.time()))
                    data["throughput"] = round(tot / elapsed, 2)
                except Exception:
                    pass

            # 2. k6 real-time terminal progress (emitted every 1s: running (01.0s), 2/2 VUs, 10 complete...)
            m_prog = re.search(r'running\\s+\\(([\\d\\.]+)[smh]+\\),\\s+(\\d+)/(\\d+)\\s+VUs(?:,\\s+(\\d+)\\s+complete)?', line)
            if m_prog:
                data["active_vus"] = int(m_prog.group(2))
                if m_prog.group(4) and data.get("total_requests", 0) == 0:
                    completed_iters = int(m_prog.group(4))
                    data["total_requests"] = completed_iters
                    elapsed = max(0.5, float(m_prog.group(1)))
                    data["throughput"] = round(completed_iters / elapsed, 2)

            # 3. Final summary / totals parsing when emitted by k6
            m_reqs = re.search(
                r'http_reqs[.]*:\\s*(\\d+)\\s+(\\d+(?:\\.\\d+)?)/s',
                line,
            )
            if m_reqs:
                data["total_requests"] = int(m_reqs.group(1))
                data["throughput"] = float(m_reqs.group(2))
            duration_line = re.search(
                r"http_req_duration[.]*:\\s*(.*)",
                line,
            )
            if duration_line:
                duration_values = dict(
                    (name, (float(value), unit))
                    for name, value, unit in re.findall(
                        r"\\b(avg|p\\(90\\)|p\\(95\\))="
                        r"(\\d+(?:\\.\\d+)?)(ms|s)\\b",
                        duration_line.group(1),
                    )
                )
                if {"avg", P90_METRIC, P95_METRIC} <= duration_values.keys():
                    data["avg_response_time"] = duration_values["avg"][0]
                    data["p90"] = duration_values[P90_METRIC][0]
                    data["p95"] = duration_values[P95_METRIC][0]
            m_vus = re.search(r'(\\d+)/(\\d+)\\s+VUs', line)
            if m_vus:
                data["active_vus"] = int(m_vus.group(1))
            m_fail = re.search(r'http_req_failed\\.*:\\s*([\\d\\.]+)%', line)
            if m_fail:
                data["error_rate"] = float(m_fail.group(1))
            m_checks = re.search(r'checks\\.*:\\s*([\\d\\.]+)%\\s*✓\\s*(\\d+)\\s*✗\\s*(\\d+)', line)
            if m_checks:
                data["passed_checks"] = int(m_checks.group(2))
                data["failed_requests"] = int(m_checks.group(3))"""

assert old_live_setup in text, "old_live_setup not found in Backend/main.py"
text = text.replace(old_live_setup, new_live_setup)

old_report_return = """    return {
        **base,
        "throughput":        round(report.requests_per_second, 2),
        "avg_response_time": round(report.avg_response_time, 2),
        "min_response_time": round(report.min_response_time or 0, 2),
        "max_response_time": round(report.max_response_time or 0, 2),
        "p90":               round(report.p90, 2),
        "p95":               round(report.p95, 2),
        "error_rate":        round(report.error_rate, 2),
        "total_requests":    report.total_requests,
        "failed_requests":   report.failed_requests,
        "passed_checks":     report.passed_checks,
        "output":            report.output,
    }"""

new_report_return = """    return {
        **base,
        "throughput":        round(report.requests_per_second, 2),
        "avg_response_time": round(report.avg_response_time, 2),
        "min_response_time": round(report.min_response_time or 0, 2),
        "max_response_time": round(report.max_response_time or 0, 2),
        "p90":               round(report.p90, 2),
        "p95":               round(report.p95, 2),
        "error_rate":        round(report.error_rate, 2),
        "total_requests":    report.total_requests,
        "failed_requests":   report.failed_requests,
        "passed_checks":     report.passed_checks,
        "output":            report.output,
        "active_vus":        test.users if test else 1,
    }"""

assert old_report_return in text, "old_report_return not found in Backend/main.py"
text = text.replace(old_report_return, new_report_return)

with open('Backend/main.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("Backend/main.py updated successfully with real-time streaming parser and active_vus!")
