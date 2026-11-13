with open('Backend/k6_runner.py', 'r', encoding='utf-8') as f:
    text = f.read().replace('\r\n', '\n')

old_code = """        requests += f\"\"\"
        console.log("Request: {name}");
        console.log("Status:", {response_var}.status);
        console.log("Body:", {response_var}.body);

        aggregateResponseTime.add({response_var}.timings.duration);

        if ({response_var}.status >= 400) {{
            aggregateErrors.add(1);
            aggregateFailureRate.add(true);
        }} else {{
            aggregateFailureRate.add(false);
        }}
\"\"\""""

new_code = """        requests += f\"\"\"
        console.log("Request: {name}");
        console.log("Status:", {response_var}.status);
        console.log("Body:", {response_var}.body);

        try {{
            console.log("__K6_RT__:" + JSON.stringify({{
                status: ({response_var} && {response_var}.status) || 0,
                duration: Math.round((({response_var} && {response_var}.timings && {response_var}.timings.duration) || 0) * 100) / 100,
                failed: !{response_var} || {response_var}.status >= 400 || {response_var}.status === 0,
                name: "{name}"
            }}));
        }} catch (_) {{}}

        aggregateResponseTime.add({response_var}.timings.duration);

        if ({response_var}.status >= 400) {{
            aggregateErrors.add(1);
            aggregateFailureRate.add(true);
        }} else {{
            aggregateFailureRate.add(false);
        }}
\"\"\""""

assert old_code in text, "old_code block not found in Backend/k6_runner.py"
text = text.replace(old_code, new_code)

with open('Backend/k6_runner.py', 'w', encoding='utf-8') as f:
    f.write(text)

print("Backend/k6_runner.py updated successfully with real-time __K6_RT__ telemetry logger!")
