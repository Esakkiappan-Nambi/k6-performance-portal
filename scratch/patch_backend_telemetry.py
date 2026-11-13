import os, re

# 1. Update Backend/k6_runner.py
with open('Backend/k6_runner.py', 'r', encoding='utf-8') as f:
    runner_code = f.read().replace('\r\n', '\n')

old_cmd_block = """    # Telemetry streaming: dynamically verify InfluxDB before attaching output
    if is_influxdb_available():
        print("[k6] InfluxDB on localhost:8086 is ONLINE. Also streaming metrics to InfluxDB.")
        k6_cmd.extend([
            "--out",
            "influxdb=http://localhost:8086/k6?pushInterval=5s",  # NOSONAR: loopback-only InfluxDB endpoint.
        ])
    else:
        print("[k6] InfluxDB offline. Streaming live telemetry natively (no InfluxDB required).")

    k6_cmd.extend([
        "--summary-export",
        summary_path,
        absolute_script_path
    ])"""

new_cmd_block = """    # Telemetry streaming: dynamically verify InfluxDB before attaching output
    if is_influxdb_available():
        print("[k6] InfluxDB on localhost:8086 is ONLINE. Also streaming metrics to InfluxDB.")
        k6_cmd.extend([
            "--out",
            "influxdb=http://localhost:8086/k6?pushInterval=5s",  # NOSONAR: loopback-only InfluxDB endpoint.
        ])
    else:
        print("[k6] InfluxDB offline. Streaming live telemetry natively (no InfluxDB required).")

    # High-frequency native real-time metric point streaming (sub-second resolution)
    telemetry_stream_path = os.path.abspath(f"{REPORT_FOLDER}/{run_id}_stream.ndjson")
    if os.path.exists(telemetry_stream_path):
        try:
            os.remove(telemetry_stream_path)
        except Exception:
            pass

    k6_cmd.extend([
        "--out",
        f"json={telemetry_stream_path}",
    ])

    k6_cmd.extend([
        "--summary-export",
        summary_path,
        absolute_script_path
    ])"""

assert old_cmd_block in runner_code, "old_cmd_block not found in Backend/k6_runner.py"
runner_code = runner_code.replace(old_cmd_block, new_cmd_block)

with open('Backend/k6_runner.py', 'w', encoding='utf-8') as f:
    f.write(runner_code)
print("Updated Backend/k6_runner.py with real-time stream flag!")

# 2. Update Backend/main.py
with open('Backend/main.py', 'r', encoding='utf-8') as f:
    main_code = f.read().replace('\r\n', '\n')

old_ensure = """def ensure_test_script_exists(test: Test, db: Session) -> str:
    \"\"\"
    Guarantees that a valid k6 script exists on disk before execution.
    If script_path is missing or non-existent, regenerates it immediately from DB.
    \"\"\"
    if test.script_path and os.path.exists(test.script_path):
        return test.script_path

    std_path = os.path.join(SCRIPT_FOLDER, f"{test.test_name}.js")
    if os.path.exists(std_path):
        test.script_path = std_path
        db.commit()
        return std_path"""

new_ensure = """def ensure_test_script_exists(test: Test, db: Session, force_regenerate: bool = False) -> str:
    \"\"\"
    Guarantees that a valid k6 script exists on disk before execution.
    If script_path is missing, non-existent, or outdated, regenerates it immediately from DB.
    \"\"\"
    std_path = os.path.join(SCRIPT_FOLDER, f"{test.test_name}.js")

    if not force_regenerate and test.script_path and os.path.exists(test.script_path):
        try:
            with open(test.script_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read(4000)
            if "__K6_RT__" in content or not test.scenario:
                return test.script_path
        except Exception:
            pass"""

assert old_ensure in main_code, "old_ensure not found in Backend/main.py"
main_code = main_code.replace(old_ensure, new_ensure)

old_run_bg_start = """        test_obj = db.query(Test).filter(Test.id == test_id).first()
        if test_obj:
            script_path = ensure_test_script_exists(test_obj, db)
        live_telemetry[test_run_id] = {"""

new_run_bg_start = """        test_obj = db.query(Test).filter(Test.id == test_id).first()
        if test_obj:
            script_path = ensure_test_script_exists(test_obj, db, force_regenerate=True)
        live_telemetry[test_run_id] = {"""

assert old_run_bg_start in main_code, "old_run_bg_start not found in Backend/main.py"
main_code = main_code.replace(old_run_bg_start, new_run_bg_start)

# Add ndjson tailer thread in run_k6_in_background
old_exec_call = """        output, summary_data, summary_path = execute_k6(
            script_path, test_run_id,
            on_process_created=on_started,
            on_output_chunk=on_chunk
        )
        metrics = extract_metrics(summary_data, output, summary_path)"""

new_exec_call = """        # Launch background real-time ndjson tailer for sub-second telemetry
        stop_event = threading.Event()
        telemetry_file = os.path.abspath(f"reports/{test_run_id}_stream.ndjson")

        def tail_telemetry_ndjson():
            for _ in range(40):
                if os.path.exists(telemetry_file) or stop_event.is_set():
                    break
                time.sleep(0.1)

            if not os.path.exists(telemetry_file):
                return

            with open(telemetry_file, "r", encoding="utf-8", errors="ignore") as f:
                durations = []
                while not stop_event.is_set():
                    line = f.readline()
                    if not line:
                        time.sleep(0.12)
                        continue

                    try:
                        obj = json.loads(line)
                        if obj.get("type") != "Point":
                            continue

                        metric = obj.get("metric")
                        val = obj.get("data", {}).get("value", 0.0)
                        data = live_telemetry.get(test_run_id)
                        if not data:
                            continue

                        if metric == "http_req_duration":
                            dur = float(val)
                            durations.append(dur)
                            if len(durations) > 2000:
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

                        elif metric == "http_reqs":
                            data["total_requests"] = data.get("total_requests", 0) + int(val)
                            elapsed = max(0.5, time.time() - data.get("_start_ts", time.time()))
                            data["throughput"] = round(data["total_requests"] / elapsed, 2)

                        elif metric == "http_req_failed":
                            if float(val) > 0:
                                data["failed_requests"] = data.get("failed_requests", 0) + 1
                            tot = data.get("total_requests", 0)
                            fails = data.get("failed_requests", 0)
                            data["error_rate"] = round((fails / tot) * 100, 2) if tot > 0 else 0.0

                        elif metric == "vus":
                            data["active_vus"] = int(val)

                        elif metric == "checks":
                            if float(val) > 0:
                                data["passed_checks"] = data.get("passed_checks", 0) + 1
                            else:
                                data["failed_requests"] = data.get("failed_requests", 0) + 1

                    except Exception:
                        pass

        tailer_thread = threading.Thread(target=tail_telemetry_ndjson, daemon=True)
        tailer_thread.start()

        try:
            output, summary_data, summary_path = execute_k6(
                script_path, test_run_id,
                on_process_created=on_started,
                on_output_chunk=on_chunk
            )
        finally:
            stop_event.set()
            tailer_thread.join(timeout=1.0)
            if os.path.exists(telemetry_file):
                try:
                    os.remove(telemetry_file)
                except Exception:
                    pass

        metrics = extract_metrics(summary_data, output, summary_path)"""

assert old_exec_call in main_code, "old_exec_call not found in Backend/main.py"
main_code = main_code.replace(old_exec_call, new_exec_call)

with open('Backend/main.py', 'w', encoding='utf-8') as f:
    f.write(main_code)
print("Updated Backend/main.py with real-time NDJSON tailer thread!")

# 3. Patch existing scripts in Backend/generated_scripts to ensure all have __K6_RT__
scripts_dir = "Backend/generated_scripts"
if os.path.exists(scripts_dir):
    patched_count = 0
    for fname in os.listdir(scripts_dir):
        if fname.endswith(".js"):
            fpath = os.path.join(scripts_dir, fname)
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            if "__K6_RT__" not in content and "aggregateResponseTime.add(" in content:
                # Insert the __K6_RT__ log right before aggregateResponseTime.add
                rt_snippet = """        try {
            console.log("__K6_RT__:" + JSON.stringify({
                status: (typeof res_0 !== 'undefined' && res_0 && res_0.status) || 0,
                duration: Math.round(((typeof res_0 !== 'undefined' && res_0 && res_0.timings && res_0.timings.duration) || 0) * 100) / 100,
                failed: typeof res_0 === 'undefined' || !res_0 || res_0.status >= 400 || res_0.status === 0,
                name: "HTTP Request"
            }));
        } catch (_) {}

        aggregateResponseTime.add("""
                content = content.replace("aggregateResponseTime.add(", rt_snippet)
                with open(fpath, "w", encoding="utf-8") as f:
                    f.write(content)
                patched_count += 1
    print(f"Patched {patched_count} existing scripts with real-time __K6_RT__ logger!")
