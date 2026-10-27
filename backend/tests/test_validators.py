from datetime import date

from app.validators.dates import find_date_near, find_dates
from app.validators.sa_id import find_id_candidates, luhn_valid, validate_sa_id
from app.validators.text import amount_after_label, parse_amounts

from conftest import make_id

TODAY = date(2026, 10, 27)


def test_luhn():
    assert luhn_valid("79927398713")
    assert not luhn_valid("79927398710")


def test_valid_id_details():
    n = make_id("910725", "5800", "0")
    v = validate_sa_id(n, TODAY)
    assert v.is_valid
    assert v.date_of_birth == date(1991, 7, 25)
    assert v.gender == "Male"
    assert v.citizenship == "South African citizen"
    assert v.masked.startswith("910725 ") and v.masked.endswith(n[-1])
    assert n[6:12] not in v.masked


def test_female_and_permanent_resident():
    v = validate_sa_id(make_id("050101", "1234", "1"), TODAY)
    assert v.is_valid and v.gender == "Female" and v.date_of_birth == date(2005, 1, 1)
    assert v.citizenship == "Permanent resident"


def test_invalid_checksum():
    n = make_id()
    bad = n[:-1] + str((int(n[-1]) + 1) % 10)
    v = validate_sa_id(bad, TODAY)
    assert v.date_ok and not v.checksum_ok and not v.is_valid


def test_invalid_date_and_citizenship():
    v = validate_sa_id(make_id("911325", "5800", "0"), TODAY)
    assert not v.date_ok
    v = validate_sa_id(make_id("910725", "5800", "7"), TODAY)
    assert not v.citizenship_ok


def test_wrong_length():
    assert not validate_sa_id("123", TODAY).format_ok


def test_find_candidates_prefers_valid_and_handles_spaces():
    good = make_id()
    bad = good[:-1] + str((int(good[-1]) + 1) % 10)
    text = f"ref {bad} id {good[:6]} {good[6:10]} {good[10:12]} {good[12]}"
    assert find_id_candidates(text)[0] == good


def test_dates():
    text = "Date of Birth 26 JUL 1991 issued 2019/03/04 expires 04-03-2029"
    found = [d for d, _ in find_dates(text)]
    assert date(1991, 7, 26) in found and date(2019, 3, 4) in found and date(2029, 3, 4) in found
    assert find_date_near(text, ["DATE OF BIRTH"]) == date(1991, 7, 26)
    assert find_date_near("Born July 26, 1991", ["BORN"]) == date(1991, 7, 26)


def test_amounts():
    assert parse_amounts("Net Pay R 12 345.67") == [12345.67]
    assert parse_amounts("Gross 18,500.00") == [18500.00]
    assert parse_amounts("Code 1234 date 2026-10-25") == []
    text = "Gross Pay  R20 000.00\nTotal Deductions 4 000.00\nNet Pay\n16 000.00"
    assert amount_after_label(text, [r"NET PAY"]) == 16000.0
    assert amount_after_label(text, [r"GROSS PAY"]) == 20000.0
