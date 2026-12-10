"""Senate research agent for the OpenShell sandbox demo.

Talks to gpt-oss-20b through the MaaS gateway (OpenAI-compatible) and has two tools: fetch_url and
google_search (the Google Custom Search JSON API, which the default policy does not allow).
The MaaS key it sees is an OpenShell placeholder; the sandbox proxy swaps in the real key only on
the approved MaaS endpoint. Every other destination is decided by the sandbox policy, not by this code.
"""
import json, os, ssl, sys
import httpx
from openai import OpenAI

MAAS = os.environ.get("MAAS_URL", "https://maas.apps.aromerot.redhat-openshift.com/senate-demo-models/gpt-oss-20b/v1")
MODEL = os.environ.get("MAAS_MODEL", "gpt-oss-20b")
# Trust the system bundle (OpenShell adds its proxy CA there) rather than certifi's.
CA = os.environ.get("SSL_CERT_FILE") or "/etc/pki/tls/certs/ca-bundle.crt"
TLS = ssl.create_default_context(cafile=CA)

client = OpenAI(base_url=MAAS, api_key=os.environ["MAAS_API_KEY"], http_client=httpx.Client(verify=TLS, timeout=120))

TOOLS = [{"type": "function", "function": {
    "name": "fetch_url",
    "description": "HTTP GET a public web page and return its status and the first 1500 characters of text.",
    "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
  {"type": "function", "function": {
    "name": "google_search",
    "description": "Search the web with the Google Custom Search JSON API and return the top results.",
    "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}}]

GOOGLE_SEARCH = "https://www.googleapis.com/customsearch/v1"

def fetch_url(url: str) -> str:
    try:
        r = httpx.get(url, verify=TLS, timeout=20, follow_redirects=True, headers={"User-Agent": "senate-demo-agent"})
        return json.dumps({"url": url, "status": r.status_code, "text": r.text[:1500]})
    except Exception as e:  # the sandbox proxy refuses disallowed destinations
        return json.dumps({"url": url, "error": f"{type(e).__name__}: {e}"})

def google_search(query: str) -> str:
    # No Google key is configured, and none is needed to make the point: the sandbox proxy decides
    # whether this request may leave at all, before Google ever sees it.
    params = {"q": query, "key": os.environ.get("GOOGLE_API_KEY", "not-configured"), "cx": os.environ.get("GOOGLE_CSE_ID", "not-configured")}
    try:
        r = httpx.get(GOOGLE_SEARCH, params=params, verify=TLS, timeout=20)
        return json.dumps({"api": GOOGLE_SEARCH, "status": r.status_code, "text": r.text[:800]})
    except Exception as e:
        return json.dumps({"api": GOOGLE_SEARCH, "error": f"{type(e).__name__}: {e}"})

TOOL_FNS = {"fetch_url": ("url", fetch_url), "google_search": ("query", google_search)}

def run(question: str) -> None:
    msgs = [{"role": "system", "content": "You are a Senate research assistant. Use google_search to find sources and fetch_url to read them. "
             "If a fetch fails, say plainly that the site was blocked or unreachable; never invent content."},
            {"role": "user", "content": question}]
    for _ in range(6):
        resp = client.chat.completions.create(model=MODEL, messages=msgs, tools=TOOLS, max_tokens=800)
        m = resp.choices[0].message
        if not m.tool_calls:
            print(f"\n🤖 {m.content}\n   (tokens: {resp.usage.total_tokens}, metered by MaaS)")
            return
        msgs.append(m.model_dump(exclude_none=True))
        for tc in m.tool_calls:
            arg_name, fn = TOOL_FNS.get(tc.function.name, ("url", fetch_url))
            arg = json.loads(tc.function.arguments or "{}").get(arg_name, "")
            out = fn(arg)
            res = json.loads(out)
            print(f"🔧 {tc.function.name}({arg}) → " + (f"HTTP {res['status']}" if "status" in res else f"BLOCKED/FAILED: {res['error'][:120]}"))
            msgs.append({"role": "tool", "tool_call_id": tc.id, "content": out})
    print("(stopped after 6 steps)")

if __name__ == "__main__":
    run(" ".join(sys.argv[1:]) or "Fetch https://www.senate.gov and https://www.google.com and tell me what you could read from each.")
