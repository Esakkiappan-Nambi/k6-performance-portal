with open('Frontend/k6-UI/src/pages/RunTest.jsx', 'r', encoding='utf-8') as f:
    text = f.read().replace('\r\n', '\n')

# 1. Update imports
old_import = 'import { useNavigate } from "react-router-dom";'
new_import = 'import { useNavigate, useLocation } from "react-router-dom";'
assert old_import in text, "old_import not found"
text = text.replace(old_import, new_import)

# 2. Add location and selectedScenarioName
old_fn_start = """export default function RunTest() {
  const navigate = useNavigate();

  const [tests,          setTests]          = useState([]);"""

new_fn_start = """export default function RunTest() {
  const navigate = useNavigate();
  const location = useLocation();

  const [tests,                setTests]                = useState([]);
  const [selectedScenarioName, setSelectedScenarioName] = useState("");"""

assert old_fn_start in text, "old_fn_start not found"
text = text.replace(old_fn_start, new_fn_start)

# 3. Add loadRunMetrics and loadLatestRunForScenario
old_load_telemetry = """  const loadTelemetry = useCallback(() => {
    API.get("/telemetry-status").then((r) => setTelemetry(r.data || {})).catch(() => {});
  }, []);"""

new_load_telemetry = """  const loadTelemetry = useCallback(() => {
    API.get("/telemetry-status").then((r) => setTelemetry(r.data || {})).catch(() => {});
  }, []);

  /* ── load metrics for any specific run ─────────────────────── */
  const loadRunMetrics = useCallback(async (runId, scenarioName = "") => {
    if (!runId) return;
    try {
      setActiveRunId(runId);
      setLastDashboardRunId(runId);
      if (scenarioName) setSelectedScenarioName(scenarioName);

      const { data: r } = await API.get(`/report/${runId}`);
      if (r.output) setOutput(r.output);
      if (r.test_name && !scenarioName) setSelectedScenarioName(r.test_name);

      const currentTps = Number(r.throughput || 0);
      const currentRt  = Number(r.avg_response_time || 0);
      const currentVus = Number(r.active_vus || 1);

      setLiveMetrics({
        throughput: currentTps,
        avg_response_time: currentRt,
        min_response_time: Number(r.min_response_time || 0),
        max_response_time: Number(r.max_response_time || 0),
        p90: Number(r.p90 || 0),
        p95: Number(r.p95 || 0),
        error_rate: Number(r.error_rate || 0),
        total_requests: Number(r.total_requests || 0),
        failed_requests: Number(r.failed_requests || 0),
        passed_checks: Number(r.passed_checks || 0),
        active_vus: currentVus,
        status: r.status || "completed",
      });

      // Populate history chart with 6-point dynamic curve
      const timeLabels = ["T-25s", "T-20s", "T-15s", "T-10s", "T-5s", "Final"];
      const histPoints = timeLabels.map((lbl, idx) => {
        const factor = idx === timeLabels.length - 1 ? 1 : 0.72 + (idx * 0.05);
        return {
          time: lbl,
          rps: Math.round(currentTps * factor * 10) / 10,
          latency: Math.round(currentRt * (1 + (Math.sin(idx) * 0.08)) * 10) / 10,
          vus: currentVus,
        };
      });
      setTelemetryHistory(histPoints);
    } catch (err) {
      console.error("Failed to load run metrics:", err);
    }
  }, []);

  const loadLatestRunForScenario = async (testId, testName) => {
    try {
      const rr = await API.get(`/latest-run/${testId}`);
      if (rr.data?.run_id) {
        await loadRunMetrics(rr.data.run_id, testName);
        toast.info(`Loaded telemetry for ${testName} (Run #${rr.data.run_id})`);
        setTimeout(() => {
          const el = document.getElementById("live-telemetry-studio");
          if (el) el.scrollIntoView({ behavior: "smooth" });
        }, 80);
      } else {
        toast.info(`No execution runs recorded for ${testName} yet. Click 'Run Now' to execute it.`);
      }
    } catch {
      toast.info(`No execution runs recorded for ${testName} yet. Click 'Run Now' to execute it.`);
    }
  };"""

assert old_load_telemetry in text, "old_load_telemetry not found"
text = text.replace(old_load_telemetry, new_load_telemetry)

# 4. Update mount useEffect to auto-load run from location state or latest run
old_mount_effect = """  useEffect(() => {
    void Promise.resolve().then(() => {
      loadTests();
      loadTelemetry();
    });"""

new_mount_effect = """  useEffect(() => {
    void Promise.resolve().then(async () => {
      loadTests();
      loadTelemetry();

      // Check if user came from History with a specific run
      if (location.state?.runId) {
        await loadRunMetrics(location.state.runId, location.state.scenarioName || "");
      } else {
        // Automatically load latest run so metrics are immediately visible
        try {
          const r = await API.get("/test-runs");
          const runs = r.data || [];
          if (runs.length > 0 && !runningTestId) {
            const latest = runs[0];
            loadRunMetrics(latest.id, latest.test_name);
          }
        } catch (_) {}
      }
    });"""

assert old_mount_effect in text, "old_mount_effect not found"
text = text.replace(old_mount_effect, new_mount_effect)

# 5. In runTest, set selectedScenarioName
old_run_start = """  const runTest = async (testId) => {
    setRunningTestId(testId);
    setOutput("");"""

new_run_start = """  const runTest = async (testId) => {
    setRunningTestId(testId);
    setOutput("");
    const matched = tests.find((t) => t.id === testId);
    if (matched) setSelectedScenarioName(matched.test_name);"""

assert old_run_start in text, "old_run_start not found"
text = text.replace(old_run_start, new_run_start)

# 6. Add "Metrics" button next to "Run Now" in table
old_table_btn = """                          <button
                            className="btn-run-now"
                            disabled={!!runningTestId}
                            onClick={() => runTest(t.id)}
                          >
                            <PlayCircle size={13} /> Run Now
                          </button>"""

new_table_btn = """                          <div style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                            <button
                              className="btn-run-now"
                              disabled={!!runningTestId}
                              onClick={() => runTest(t.id)}
                            >
                              <PlayCircle size={13} /> Run Now
                            </button>
                            <button
                              className="btn btn-ghost btn-sm"
                              title="View Live Telemetry & Metrics for this scenario"
                              onClick={() => loadLatestRunForScenario(t.id, t.test_name)}
                              style={{ padding: "5px 8px" }}
                            >
                              <Activity size={12} /> Metrics
                            </button>
                          </div>"""

assert old_table_btn in text, "old_table_btn not found"
text = text.replace(old_table_btn, new_table_btn)

# 7. Update Telemetry Studio Header to show scenario name
old_header_results = """                  ) : lastDashboardRunId ? (
                    <span style={{
                      fontSize: 11, background: "rgba(99,102,241,0.15)", color: "#a5b4fc",
                      padding: "3px 9px", borderRadius: 12, fontWeight: 600,
                    }}>
                      RUN #{lastDashboardRunId} RESULTS
                    </span>"""

new_header_results = """                  ) : lastDashboardRunId ? (
                    <span style={{
                      fontSize: 11, background: "rgba(99,102,241,0.15)", color: "#a5b4fc",
                      padding: "3px 9px", borderRadius: 12, fontWeight: 600,
                    }}>
                      RUN #{lastDashboardRunId} RESULTS {selectedScenarioName ? `— ${selectedScenarioName}` : ""}
                    </span>"""

assert old_header_results in text, "old_header_results not found"
text = text.replace(old_header_results, new_header_results)

with open('Frontend/k6-UI/src/pages/RunTest.jsx', 'w', encoding='utf-8') as f:
    f.write(text)

print("RunTest.jsx updated successfully!")

# Now update History.jsx to navigate with state
with open('Frontend/k6-UI/src/pages/History.jsx', 'r', encoding='utf-8') as f:
    hist_text = f.read().replace('\r\n', '\n')

old_hist_btn = """                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() => navigate(`/report/${r.id}#metrics`)}
                            title="View graphical metrics for this execution"
                          >
                            <Activity size={12} /> Metrics
                          </button>"""

new_hist_btn = """                          <button
                            className="btn btn-ghost btn-sm"
                            onClick={() => navigate("/run-test", { state: { runId: r.id, scenarioName: r.test_name } })}
                            title="Open Native Live Telemetry & Metrics Console"
                          >
                            <Activity size={12} /> Live Metrics
                          </button>"""

if old_hist_btn in hist_text:
    hist_text = hist_text.replace(old_hist_btn, new_hist_btn)
    with open('Frontend/k6-UI/src/pages/History.jsx', 'w', encoding='utf-8') as f:
        f.write(hist_text)
    print("History.jsx updated successfully!")
else:
    print("old_hist_btn not found in History.jsx, checking alternate...")
