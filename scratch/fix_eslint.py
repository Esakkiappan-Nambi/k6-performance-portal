with open('Frontend/k6-UI/src/pages/RunTest.jsx', 'r', encoding='utf-8') as f:
    text = f.read().replace('\r\n', '\n')

old_code = """        try {
          const r = await API.get("/test-runs");
          const runs = r.data || [];
          if (runs.length > 0 && !runningTestId) {
            const latest = runs[0];
            loadRunMetrics(latest.id, latest.test_name);
          }
        } catch (_) {}
      }
    });"""

new_code = """        try {
          const r = await API.get("/test-runs");
          const runs = r.data || [];
          if (runs.length > 0 && !runningTestId) {
            const latest = runs[0];
            loadRunMetrics(latest.id, latest.test_name);
          }
        } catch {
          /* ignore auto-load error */
        }
      }
    });"""

assert old_code in text, "old_code not found in RunTest.jsx"
text = text.replace(old_code, new_code)

old_deps = "}, [loadTests, loadTelemetry, pollForResult, runningTestId]);"
new_deps = "}, [loadTests, loadTelemetry, pollForResult, runningTestId, loadRunMetrics, location.state]);"

assert old_deps in text, "old_deps not found in RunTest.jsx"
text = text.replace(old_deps, new_deps)

with open('Frontend/k6-UI/src/pages/RunTest.jsx', 'w', encoding='utf-8') as f:
    f.write(text)

print("RunTest.jsx eslint issues resolved!")
