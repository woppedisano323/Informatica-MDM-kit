#!/usr/bin/env python3
"""
MDM Party Link — Full Script
Steps:
  1. Fetch all records from MER_AccountMaster and MER_VendorMaster
  2. Fuzzy match company names in Python
  3. Write review CSV — consultant sets action = LINK or SKIP
  4. Run again with --link flag to bulk-create relationships for LINK rows

Usage:
  python3 mdm_party_link.py              # generate review CSV
  python3 mdm_party_link.py --link       # create relationships from approved CSV
"""
import getpass, requests, csv, sys, os
from datetime import datetime

try:
    from rapidfuzz import fuzz
except ImportError:
    print("⚠️  rapidfuzz not installed. Run: pip3 install rapidfuzz")
    sys.exit(1)

try:
    import openpyxl
    from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter
except ImportError:
    print("⚠️  openpyxl not installed. Run: pip3 install openpyxl")
    sys.exit(1)

IDS_URL   = "https://dmp-us.informaticacloud.com"
MDM_URL   = "https://usw1-mdm.dmp-us.informaticacloud.com"
META_URL  = f"https://usw1-mdm.dmp-us.informaticacloud.com/metadata/api/v2/objects/relationship"
NONCE    = "partylink2"

SEARCH_URL       = f"{MDM_URL}/search/public/api/v1/search"
RELATIONSHIP_URL = f"{MDM_URL}/business-entity/public/api/v1/relationship"

# Internal ID of the "Account to Vendor" relationship asset
RELATIONSHIP_ID  = "account_to_vendor_v1"

# Fuzzy match threshold — pairs scoring below this are excluded from the review CSV
MATCH_THRESHOLD  = 80

PAGE_SIZE = 200

OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))


# ── Auth ──────────────────────────────────────────────────────────────────────

def login(username, password):
    resp = requests.post(
        f"{IDS_URL}/identity-service/api/v1/Login",
        json={"username": username, "password": password},
        timeout=30)
    resp.raise_for_status()
    session_id = resp.json()["sessionId"]
    r = requests.get(
        f"{IDS_URL}/identity-service/api/v1/jwt/Token?client_id=idmc_app&nonce={NONCE}",
        headers={"IDS-SESSION-ID": session_id},
        cookies={"USER_SESSION": session_id},
        timeout=30)
    r.raise_for_status()
    jwt = r.json().get("token") or r.json().get("jwt_token") or r.json().get("access_token")
    print("✓ Auth OK")
    return session_id, jwt


# ── Metadata lookup ───────────────────────────────────────────────────────────

def lookup_relationship(session_id, name):
    hdrs = {"Accept": "application/json", "IDS-SESSION-ID": session_id}
    resp = requests.get(f"{META_URL}?name={requests.utils.quote(name)}",
                        headers=hdrs, timeout=30)
    resp.raise_for_status()
    import json
    print(json.dumps(resp.json(), indent=2))


# ── Fetch all records (paginated) ─────────────────────────────────────────────

def fetch_all(session_id, entity_type, name_field):
    hdrs = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "IDS-SESSION-ID": session_id,
    }
    records = []
    offset = 0
    while True:
        body = {
            "entityType":     entity_type,
            "search":         "*",
            "recordsToReturn": PAGE_SIZE,
            "recordOffset":   offset,
        }
        resp = requests.post(SEARCH_URL, headers=hdrs, json=body, timeout=30)
        resp.raise_for_status()
        result = resp.json()["searchResult"]
        batch = result.get("records", [])
        records.extend(batch)
        total = result.get("hits", 0)
        offset += PAGE_SIZE
        print(f"  Fetched {len(records)}/{total} from {entity_type}")
        if len(records) >= total or not batch:
            break
    return records


# ── Fuzzy match ───────────────────────────────────────────────────────────────

def fuzzy_match(acct_records, vnd_records, acct_name_field, vnd_name_field, threshold):
    pairs = []
    for a in acct_records:
        a_name = a.get(acct_name_field, "")
        a_id   = a["_meta"]["businessId"]
        if not a_name:
            continue
        for v in vnd_records:
            v_name = v.get(vnd_name_field, "")
            v_id   = v["_meta"]["businessId"]
            if not v_name:
                continue
            score = fuzz.token_sort_ratio(a_name.lower(), v_name.lower())
            if score >= threshold:
                pairs.append({
                    "acct_businessId": a_id,
                    "acct_name":       a_name,
                    "vnd_businessId":  v_id,
                    "vnd_name":        v_name,
                    "match_score":     score,
                    "action":          "",   # consultant fills: LINK or SKIP
                    "notes":           "",
                })
    # Sort by score descending
    pairs.sort(key=lambda x: x["match_score"], reverse=True)
    return pairs


# ── Write review workbook ─────────────────────────────────────────────────────

NAVY  = "1F3864"
GREEN = "C8E6C9"
AMBER = "FFF9C4"
RED   = "FFCDD2"
LGREY = "F5F5F5"
WHITE = "FFFFFF"

def _border():
    s = Side(style="thin", color="CCCCCC")
    return Border(left=s, right=s, top=s, bottom=s)

def write_review_workbook(pairs, path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Party Link Review"

    # Header
    headers = ["Account Business ID", "Account Name", "Vendor Business ID",
               "Vendor Name", "Match Score", "Action", "Notes"]
    col_widths = [22, 30, 22, 30, 13, 10, 30]

    header_fill = PatternFill("solid", fgColor=NAVY)
    header_font = Font(bold=True, color=WHITE, size=10)

    for col, (h, w) in enumerate(zip(headers, col_widths), start=1):
        cell = ws.cell(row=1, column=col, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=False)
        cell.border = _border()
        ws.column_dimensions[get_column_letter(col)].width = w

    ws.row_dimensions[1].height = 20
    ws.freeze_panes = "A2"

    # Data rows
    for row_idx, p in enumerate(pairs, start=2):
        score = p["match_score"]

        # Score color
        if score >= 90:
            score_fill = PatternFill("solid", fgColor=GREEN)
        elif score >= 80:
            score_fill = PatternFill("solid", fgColor=AMBER)
        else:
            score_fill = PatternFill("solid", fgColor=RED)

        row_fill = PatternFill("solid", fgColor=LGREY if row_idx % 2 == 0 else WHITE)

        values = [p["acct_businessId"], p["acct_name"], p["vnd_businessId"],
                  p["vnd_name"], score, p["action"], p["notes"]]

        for col, val in enumerate(values, start=1):
            cell = ws.cell(row=row_idx, column=col, value=val)
            cell.border = _border()
            cell.alignment = Alignment(horizontal="left", vertical="center")
            cell.font = Font(size=9)
            if col == 5:  # score column
                cell.fill = score_fill
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.fill = row_fill

    # Dropdown validation on Action column (col 6)
    dv = DataValidation(type="list", formula1='"LINK,SKIP"', allow_blank=True,
                        showDropDown=False)
    dv.sqref = f"F2:F{len(pairs) + 1}"
    ws.add_data_validation(dv)

    # Legend below data
    legend_row = len(pairs) + 3
    ws.cell(row=legend_row, column=1, value="Score Legend:").font = Font(bold=True, size=9)
    for col, (label, color) in enumerate([
        ("≥ 90 — High confidence", GREEN),
        ("80–89 — Review carefully", AMBER),
        ("< 80 — Low confidence", RED),
    ], start=2):
        cell = ws.cell(row=legend_row, column=col, value=label)
        cell.fill = PatternFill("solid", fgColor=color)
        cell.font = Font(size=9)
        cell.border = _border()

    wb.save(path)
    print(f"✓ Review workbook written: {path}")
    print(f"  {len(pairs)} candidate pairs — open the file, set Action = LINK or SKIP for each row")
    print(f"  Then run: python3 {os.path.basename(__file__)} --link")


# ── Create relationships ──────────────────────────────────────────────────────

def create_relationships(session_id, review_xlsx_path):
    hdrs = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "IDS-SESSION-ID": session_id,
    }
    results = []
    wb = openpyxl.load_workbook(review_xlsx_path)
    ws = wb.active
    headers = [cell.value for cell in ws[1]]
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if any(v is not None for v in row):
            rows.append(dict(zip(headers, row)))

    # Map header names to keys used below
    col_map = {
        "Account Business ID": "acct_businessId",
        "Account Name":        "acct_name",
        "Vendor Business ID":  "vnd_businessId",
        "Vendor Name":         "vnd_name",
        "Action":              "action",
    }
    normalized = []
    for r in rows:
        normalized.append({col_map.get(k, k): v for k, v in r.items()})

    link_rows = [r for r in normalized if r.get("action") and str(r["action"]).strip().upper() == "LINK"]
    print(f"\n── Creating {len(link_rows)} relationship(s) ──")

    for row in link_rows:
        body = {
            "_from": {
                "businessEntity": "mer_accountmaster",
                "businessId":     row["acct_businessId"],
            },
            "_to": {
                "businessEntity": "mer_vendormaster",
                "businessId":     row["vnd_businessId"],
            },
        }
        url = f"{RELATIONSHIP_URL}/{RELATIONSHIP_ID}?sourceSystem=c360.default.system"
        try:
            resp = requests.post(url, headers=hdrs, json=body, timeout=30)
            resp.raise_for_status()
            status = "SUCCESS"
            detail = resp.json()
        except requests.HTTPError as e:
            status = "FAILED"
            try:
                detail = str(e) + " | " + resp.text
            except Exception:
                detail = str(e)

        results.append({
            "acct_businessId": row.get("acct_businessId", ""),
            "acct_name":       row.get("acct_name", ""),
            "vnd_businessId":  row.get("vnd_businessId", ""),
            "vnd_name":        row.get("vnd_name", ""),
            "status":          status,
            "detail":          str(detail),
        })
        icon = "✓" if status == "SUCCESS" else "✗"
        print(f"  {icon} {row.get('acct_name','')} ↔ {row.get('vnd_name','')} — {status}")
        if status == "FAILED":
            print(f"    {detail}")

    # Write results log
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(OUTPUT_DIR, f"party_link_results_{ts}.csv")
    with open(log_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["acct_businessId", "acct_name",
                                           "vnd_businessId", "vnd_name", "status", "detail"])
        w.writeheader()
        w.writerows(results)

    success = sum(1 for r in results if r["status"] == "SUCCESS")
    print(f"\n✓ Done — {success}/{len(link_rows)} relationships created")
    print(f"  Results log: {log_path}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    link_mode   = "--link"   in sys.argv
    lookup_mode = "--lookup" in sys.argv

    username = input("IDMC username: ")
    password = getpass.getpass("Password: ")
    session_id, jwt = login(username, password)

    review_xlsx = os.path.join(OUTPUT_DIR, "party_link_review.xlsx")

    if lookup_mode:
        lookup_relationship(session_id, "Account to Vendor")
        return

    if link_mode:
        if not os.path.exists(review_xlsx):
            print(f"✗ Review workbook not found: {review_xlsx}")
            print("  Run without --link first to generate it.")
            sys.exit(1)
        create_relationships(session_id, review_xlsx)
    else:
        print("\n── Fetching MER_AccountMaster records ──")
        acct_records = fetch_all(session_id, "mer_accountmaster",
                                 "mer_accountmaster.x_company_name")

        print("\n── Fetching MER_VendorMaster records ──")
        vnd_records = fetch_all(session_id, "mer_vendormaster",
                                "mer_vendormaster.x_legal_name")

        print(f"\n── Fuzzy matching (threshold: {MATCH_THRESHOLD}) ──")
        pairs = fuzzy_match(
            acct_records, vnd_records,
            "mer_accountmaster.x_company_name",
            "mer_vendormaster.x_legal_name",
            MATCH_THRESHOLD
        )
        print(f"  {len(pairs)} candidate pair(s) found above threshold")

        write_review_workbook(pairs, review_xlsx)

if __name__ == "__main__":
    main()
