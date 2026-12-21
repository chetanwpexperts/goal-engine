"""The Microsoft agent's hands work on real files: scan, fix (a copy, with every change listed), compare, big files."""

import os
import resource
import time

from openpyxl import Workbook, load_workbook

from app.products.sheetu import office


def _book(tmp_path, name="a.xlsx"):
    wb = Workbook()
    ws = wb.active
    ws.title = "Sales"
    ws.append(["Invoice No", "Customer", "Qty", "Rate", "Amount"])
    for i in range(2, 12):
        ws.append([f"INV{i:03}", f" Customer  {i} ", i, "1,200" if i == 3 else 100, f"=C{i}*D{i}"])
    ws["E7"] = "=C7*#REF!"           # broken reference
    ws["E9"] = "=C9+D9"             # the odd one out
    ws.append(["INV011", " Customer  11 ", 11, 100, "=C12*D12"])  # duplicate of row 11? (different amount formula row)
    ws["B4"].font = ws["B4"].font.copy(bold=True)
    p = tmp_path / name
    wb.save(p)
    return str(p)


def test_scan_finds_the_real_problems(tmp_path):
    r = office.scan(_book(tmp_path))
    s = r["sheets"][0]
    assert s["broken_refs"] == ["E7"]
    assert "E9" in s["odd_formulas"]
    assert "D3" in s["text_number_cells"]
    assert s["spaces"] >= 10
    assert r["summary"]["rows"] == 11


def test_fix_makes_a_copy_and_lists_changes(tmp_path):
    src = _book(tmp_path)
    before = open(src, "rb").read()
    out = str(tmp_path / "fixed.xlsx")
    res = office.fix(src, out, ["trim_spaces", "text_to_number", "fix_broken_refs"])
    assert open(src, "rb").read() == before                      # original untouched
    assert res["formatting_kept"] and res["changes"]["fix_broken_refs"] == 1
    wb = load_workbook(out)
    ws = wb["Sales"]
    assert ws["E7"].value == "=C7*D7"
    assert ws["D3"].value == 1200
    assert ws["B2"].value == "Customer 2"
    assert ws["B4"].font.bold
    assert wb["Changes by Qerycel"].max_row > 10


def test_text_number_keeps_ids_and_phones():
    assert office.text_number("1,20,000") == 120000
    assert office.text_number("₹ 450") == 450
    assert office.text_number("15%") == 0.15
    for keep in ("00123", "9876543210123", "INV001", "110 001 A"):
        assert office.text_number(keep) is None


def _sheet(path, rows, header=("Emp ID", "Name", "Salary")):
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Data")
    ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    wb.save(path)


def test_compare_two_files(tmp_path):
    a, b, out = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx"), str(tmp_path / "report.xlsx")
    _sheet(a, [("E1", "Asha", 1000), ("E2", "Ravi", 2000), ("E3", "Neha", 3000)])
    _sheet(b, [("E1 ", "asha", "1,000"), ("E2", "Ravi", 2500), ("E4", "Amit", 4000)])
    r = office.compare(a, b, out)
    assert r["key"] == "Emp ID"
    assert (r["only_in_a"], r["only_in_b"], r["changed_rows"], r["changed_cells"]) == (1, 1, 1, 1)
    wb = load_workbook(out, read_only=True)
    changed = list(wb["Changed"].iter_rows(values_only=True))
    assert changed[1][:4] == ("E2", "Salary", "2000", "2500")


def test_big_file_streams_with_low_memory(tmp_path):
    n = 150_000
    a, b, out = str(tmp_path / "big_a.xlsx"), str(tmp_path / "big_b.xlsx"), str(tmp_path / "big_report.xlsx")
    _sheet(a, ((f"E{i}", f"Name {i}", i) for i in range(n)))
    _sheet(b, ((f"E{i}", f"Name {i}", i + (1 if i % 1000 == 0 else 0)) for i in range(1, n + 1)))
    start, mem0 = time.time(), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    r = office.compare(a, b, out)
    took = time.time() - start
    grew_mb = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - mem0) / 1024
    assert (r["only_in_a"], r["only_in_b"], r["changed_rows"]) == (1, 1, n // 1000 - 1)
    assert grew_mb < 300, grew_mb
    assert took < 120, took
    scan = office.scan(a)
    assert scan["summary"]["rows"] == n


def test_csv_fix(tmp_path):
    p = tmp_path / "bank.csv"
    p.write_text("Date,Narration,Amount\n01/10/2026, UPI  payment ,\"1,250.50\"\n01/10/2026, UPI  payment ,\"1,250.50\"\n", encoding="utf-8")
    out = str(tmp_path / "bank_fixed.csv")
    r = office.fix(str(p), out, ["trim_spaces", "text_to_number", "remove_duplicates"])
    lines = open(out, encoding="utf-8-sig").read().splitlines()
    assert lines[1] == "01/10/2026,UPI payment,1250.5" and len(lines) == 2
    assert r["changes"]["remove_duplicates"] == 1


def test_same_word_different_capitals_is_found_and_fixed(tmp_path):
    from openpyxl import Workbook as WB

    wb = WB()
    ws = wb.active
    ws.title = "Messy"
    ws.append(["Name", "Department"])
    for n, d in [("A", "Finance"), ("B", "finance"), ("C", "Finance"), ("D", "sales"), ("E", "Sales"), ("F", "Sales"), ("G", "IT")]:
        ws.append([n, d])
    src = str(tmp_path / "messy.xlsx")
    wb.save(src)
    r = office.scan(src)
    assert r["summary"]["case_mixed"] == 2 and set(r["sheets"][0]["case_cells"]) == {"B3", "B5"}
    out = str(tmp_path / "messy_fixed.xlsx")
    res = office.fix(src, out, ["fix_case"])
    assert res["changes"]["fix_case"] == 2
    got = [c.value for c in load_workbook(out)["Messy"]["B"]][1:]
    assert got == ["Finance", "Finance", "Finance", "Sales", "Sales", "Sales", "IT"]
    first = list(load_workbook(out)["Changes by Qerycel"].iter_rows(values_only=True))[1]
    assert first[0].startswith("Capital/small letters")


def _hold_lane(q):
    from app.products.sheetu.office_agent import _big_lane

    _big_lane.acquire()
    q.put("held")
    import time

    time.sleep(1.0)
    _big_lane.release()


def test_one_big_file_at_a_time_across_processes():
    """Two app processes never work on two big files at once (shared server RAM)."""
    import multiprocessing as mp
    import time

    from app.products.sheetu.office_agent import _big_lane

    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    p = ctx.Process(target=_hold_lane, args=(q,))
    p.start()
    assert q.get(timeout=30) == "held"
    t0 = time.monotonic()
    _big_lane.acquire()                 # waits for the other process to finish
    waited = time.monotonic() - t0
    _big_lane.release()
    p.join(10)
    assert waited >= 0.5, waited


def test_blank_cells_and_bad_emails_are_listed_not_changed(tmp_path):
    wb = Workbook(); ws = wb.active; ws.title = "Customers"
    ws.append(["Customer ID", "Name", "Email", "City", "Amount", "Notes"])
    ws.append(["C001", "Ava", "ava@example.com", "Pune", 1200, None])
    ws.append(["C002", "Liam", "liam@example.com", "Delhi", None, None])
    ws.append(["C003", "Noah", None, "Mumbai", 900, "call back"])
    ws.append(["C004", "Emma", "emma@example.com", None, 450, None])
    ws.append(["C005", "Ravi", "ravi.das@example", "Chennai", 300, None])
    p = tmp_path / "c.xlsx"; wb.save(p)
    rep = office.scan(str(p))
    sh = rep["sheets"][0]
    assert rep["summary"]["missing_values"] == 3                 # Amount, Email, City gaps; a mostly empty Notes column is not 'missing'
    assert sorted(sh["missing_cells"]) == ["C4", "D5", "E3"]
    assert rep["summary"]["bad_emails"] == 1 and sh["bad_emails"] == [["C6", "ravi.das@example"]]
    assert load_workbook(p).active["E3"].value is None           # the scan never writes


def test_a_short_or_sparse_sheet_has_no_missing_values(tmp_path):
    p = tmp_path / "s.csv"
    p.write_text("name,phone\nA,\nB,\n")
    assert office.scan(str(p))["summary"].get("missing_values", 0) == 0
