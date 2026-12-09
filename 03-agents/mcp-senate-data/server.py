"""Senate Data MCP server (senate-demo).

Read-only tools over public U.S. Senate / GPO data feeds:
  - senate.gov: senators contact list, committee rosters, committee hearing schedule
  - govinfo.gov: bill status (BILLSTATUS bulk data) and newly published bills (RSS)

Transport: MCP streamable HTTP on :8000/mcp
"""
from __future__ import annotations

import html
import os
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

UA = {"User-Agent": "senate-demo-mcp/1.0 (+OpenShift AI demo)"}
TTL = int(os.environ.get("CACHE_TTL_SECONDS", "3600"))
CONGRESS = int(os.environ.get("CURRENT_CONGRESS", "119"))

SENATORS_URL = "https://www.senate.gov/general/contact_information/senators_cfm.xml"
CMTE_URL = "https://www.senate.gov/general/committee_membership/committee_memberships_{code}.xml"
HEARINGS_URL = "https://www.senate.gov/general/committee_schedules/hearings.xml"
BILLSTATUS_URL = "https://www.govinfo.gov/bulkdata/BILLSTATUS/{congress}/{type}/BILLSTATUS-{congress}{type}{number}.xml"
BILLS_RSS_URL = "https://www.govinfo.gov/rss/bills.xml"

# Senate committee codes (senate.gov), with search aliases
COMMITTEES: dict[str, list[str]] = {
    "SSAF": ["agriculture", "nutrition", "forestry"],
    "SSAP": ["appropriations"],
    "SSAS": ["armed services", "defense", "military"],
    "SSBK": ["banking", "housing", "urban affairs"],
    "SSBU": ["budget"],
    "SSCM": ["commerce", "science", "transportation"],
    "SSEG": ["energy", "natural resources"],
    "SSEV": ["environment", "public works", "epw"],
    "SSFI": ["finance", "tax"],
    "SSFR": ["foreign relations", "foreign policy"],
    "SSHR": ["health", "education", "labor", "pensions", "help"],
    "SSGA": ["homeland security", "governmental affairs", "hsgac"],
    "SSJU": ["judiciary", "judges", "nominations"],
    "SSRA": ["rules", "administration"],
    "SSSB": ["small business", "entrepreneurship"],
    "SSVA": ["veterans", "veterans affairs"],
    "SLIA": ["indian affairs"],
    "SLIN": ["intelligence", "intel"],
    "SPAG": ["aging"],
    "SLET": ["ethics"],
}

mcp = FastMCP(
    "senate-data",
    instructions=(
        "Tools for live, public U.S. Senate information: senators, committee rosters, "
        "upcoming committee hearings, bill status and newly published bills. "
        "Only state facts present in tool results, and cite only the exact source URLs returned by the tools."
    ),
    host="0.0.0.0",
    port=int(os.environ.get("PORT", "8000")),
)

_cache: dict[str, tuple[float, Any]] = {}
_http = httpx.Client(headers=UA, timeout=20, follow_redirects=True)


def _get(url: str) -> bytes:
    hit = _cache.get(url)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    r = _http.get(url)
    r.raise_for_status()
    _cache[url] = (time.time(), r.content)
    return r.content


def _xml(url: str) -> ET.Element:
    return ET.fromstring(_get(url))


def _txt(e: ET.Element | None, path: str) -> str:
    if e is None:
        return ""
    v = e.findtext(path)
    return re.sub(r"\s+", " ", v).strip() if v else ""


def _strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _resolve_committee(query: str) -> str | None:
    q = query.strip().lower()
    code = q.upper().replace("00", "")[:4]
    if code in COMMITTEES:
        return code
    for c, aliases in COMMITTEES.items():
        if any(a in q or q in a for a in aliases):
            return c
    return None


def _committee(code: str) -> dict[str, Any]:
    root = _xml(CMTE_URL.format(code=code))
    c = root.find("committees")
    members = [
        {
            "name": f"{_txt(m, 'name/first')} {_txt(m, 'name/last')}",
            "party": _txt(m, "party"),
            "state": _txt(m, "state"),
            "position": _txt(m, "position"),
        }
        for m in c.findall("members/member")
    ]
    subs = [_txt(s, "subcommittee_name") for s in c.findall("subcommittee")]
    return {
        "committee": _txt(c, "committee_name"),
        "code": _txt(c, "committee_code"),
        "majority_party": _txt(c, "majority_party"),
        "members": members,
        "subcommittees": [s for s in subs if s],
        "source": CMTE_URL.format(code=code),
    }


@mcp.tool()
def list_senators(state: str | None = None, party: str | None = None) -> dict[str, Any]:
    """List current U.S. senators with office contact info.

    Args:
        state: optional two-letter state code, e.g. "VA"
        party: optional party letter: "D", "R" or "I"
    """
    out = []
    for m in _xml(SENATORS_URL).findall("member"):
        rec = {
            "name": f"{_txt(m, 'first_name')} {_txt(m, 'last_name')}",
            "party": _txt(m, "party"),
            "state": _txt(m, "state"),
            "class": _txt(m, "class"),
            "office": _txt(m, "address"),
            "phone": _txt(m, "phone"),
            "website": _txt(m, "website"),
            "bioguide_id": _txt(m, "bioguide_id"),
        }
        if state and rec["state"].upper() != state.strip().upper():
            continue
        if party and rec["party"].upper() != party.strip().upper()[:1]:
            continue
        out.append(rec)
    return {"count": len(out), "senators": out, "source": SENATORS_URL}


@mcp.tool()
def get_committee(committee: str) -> dict[str, Any]:
    """Get a Senate committee's roster (chair, ranking member, members) and subcommittees.

    Args:
        committee: committee name or keyword (e.g. "Judiciary", "armed services", "HELP") or code (e.g. "SSJU")
    """
    code = _resolve_committee(committee)
    if not code:
        return {"error": f"Unknown committee '{committee}'", "known": sorted(COMMITTEES)}
    return _committee(code)


@mcp.tool()
def find_senator_committees(last_name: str) -> dict[str, Any]:
    """Find every Senate committee a senator sits on, with their position (Chairman, Ranking, Member).

    Args:
        last_name: senator's last name, e.g. "Klobuchar"
    """
    ln = last_name.strip().lower()
    hits = []
    for code in COMMITTEES:
        try:
            c = _committee(code)
        except Exception:  # a committee feed may be temporarily unavailable
            continue
        for m in c["members"]:
            if m["name"].split()[-1].lower() == ln:
                hits.append({"committee": c["committee"], "code": code, "position": m["position"],
                             "senator": f"{m['name']} ({m['party']}-{m['state']})", "source": c["source"]})
    return {"count": len(hits), "assignments": hits}


@mcp.tool()
def list_committee_hearings(committee: str | None = None, days_ahead: int = 14) -> dict[str, Any]:
    """List scheduled Senate committee hearings and business meetings.

    Args:
        committee: optional committee name/keyword to filter (e.g. "Judiciary")
        days_ahead: only include meetings within this many days from today (default 14)
    """
    code = _resolve_committee(committee) if committee else None
    horizon = date.today() + timedelta(days=max(0, days_ahead))
    out = []
    for m in _xml(HEARINGS_URL).findall("meeting"):
        d = _txt(m, "date_iso_8601")
        try:
            if date.fromisoformat(d) > horizon:
                continue
        except ValueError:
            pass
        if code and not _txt(m, "cmte_code").startswith(code):
            continue
        docs = [_strip_html(a.get("document_description", ""))[:200] for a in m.findall("Documents/AssociatedDocument")]
        out.append({
            "date": d, "day": _txt(m, "day_of_week"), "time": _txt(m, "time"), "_t": _txt(m, "time_iso_8601"),
            "committee": _txt(m, "committee"), "type": _txt(m, "type"), "room": _txt(m, "room"),
            "matter": _txt(m, "matter"), "documents": docs[:10], "video": _txt(m, "video_url"),
        })
    out.sort(key=lambda x: (x["date"], x.pop("_t")))
    return {"count": len(out), "meetings": out, "source": HEARINGS_URL}


def _parse_bill_id(bill: str) -> tuple[str, int] | None:
    m = re.match(r"^\s*(s\.?\s*j\.?\s*res|s\.?\s*con\.?\s*res|s\.?\s*res|h\.?\s*r|s|hr|hjres|sjres|hres|sres|hconres|sconres)\.?\s*(\d+)\s*$",
                 bill.strip().lower())
    if not m:
        return None
    t = re.sub(r"[\s.]", "", m.group(1)).replace("hr", "hr")
    return t, int(m.group(2))


@mcp.tool()
def get_bill(bill: str, congress: int | None = None) -> dict[str, Any]:
    """Get status of a bill: title, sponsor, cosponsors, committees, latest action, CRS summary, text link.

    Args:
        bill: bill identifier, e.g. "S. 5", "S.1234", "H.R. 1", "S.Res. 12"
        congress: Congress number (default: current, 119)
    """
    p = _parse_bill_id(bill)
    if not p:
        return {"error": f"Could not parse bill id '{bill}'. Use forms like 'S. 5' or 'H.R. 1'."}
    btype, num = p
    cg = congress or CONGRESS
    url = BILLSTATUS_URL.format(congress=cg, type=btype, number=num)
    try:
        b = _xml(url).find("bill")
    except httpx.HTTPStatusError as e:
        return {"error": f"No bill status found for {bill} in the {cg}th Congress (HTTP {e.response.status_code}).", "source": url}
    summaries = b.findall("summaries/summary")
    summary = _strip_html(summaries[-1].findtext("text") or "") if summaries else ""
    actions = [{"date": _txt(a, "actionDate"), "text": _txt(a, "text")} for a in b.findall("actions/item")]
    actions.sort(key=lambda a: a["date"], reverse=True)
    texts = [{"version": _txt(t, "type"), "url": _txt(t, "formats/item/url")} for t in b.findall("textVersions/item")]
    return {
        "bill": f"{_txt(b, 'type')} {_txt(b, 'number')} ({cg}th Congress)",
        "title": _txt(b, "title"),
        "introduced": _txt(b, "introducedDate"),
        "sponsor": _txt(b, "sponsors/item/fullName"),
        "cosponsors": len(b.findall("cosponsors/item")),
        "policy_area": _txt(b, "policyArea/name"),
        "committees": [_txt(c, "name") for c in b.findall("committees/item")],
        "latest_action": {"date": _txt(b, "latestAction/actionDate"), "text": _txt(b, "latestAction/text")},
        "recent_actions": actions[:8],
        "laws": [_txt(l, "number") for l in b.findall("laws/item")],
        "crs_summary": summary[:2500],
        "text_versions": texts[:5],
        "source": url,
    }


@mcp.tool()
def recent_bills(limit: int = 10, chamber: str | None = None) -> dict[str, Any]:
    """List bills most recently published on GovInfo.

    Args:
        limit: max number of bills (default 10, max 50)
        chamber: optional "senate" or "house" filter
    """
    root = _xml(BILLS_RSS_URL)
    out = []
    for it in root.findall("channel/item"):
        title = _strip_html(_txt(it, "title")).replace(" ", " ")
        guid = _txt(it, "guid")
        is_senate = re.match(r"BILLS-\d+s", guid) is not None
        if chamber and ((chamber.lower().startswith("s")) != is_senate):
            continue
        out.append({"title": title, "published": _txt(it, "pubDate"), "id": guid, "link": _txt(it, "link")})
        if len(out) >= min(max(limit, 1), 50):
            break
    return {"count": len(out), "bills": out, "source": BILLS_RSS_URL}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
