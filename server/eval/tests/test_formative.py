"""Formative study analysis on a small synthetic Google Forms export."""

import csv

import pytest

from beliefnav_core.config import FormativeConfig
from beliefnav_eval import formative as fm

HEADERS = [
    "Timestamp",
    "Q0. Consent",
    "Q2. How long have you been coming to the PJ block?",
    "Q3. How well do you know the PJ block's layout?",
    "Q7. Have you ever ended up on the wrong floor or wrong corridor?",
    "Q8. What made finding places hard? (select all that apply)",
    "Q10. The last time this happened, how much time did you lose?",
    "Q12a. Something you needed",
    "Q13. When you look for something, do you think of a place name?",
    "Q16. How important is each of these? [Distance]",
    "S5a. You are a parent... What would you type or say?",
    "S5b. Which place would you go to, if you know one?",
]


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADERS)
        w.writerows(rows)


def test_column_keys():
    assert fm.column_key("Q7. Have you ever ...") == "Q7"
    assert fm.column_key("Q12a. Something") == "Q12a"
    assert fm.column_key("Q16. Importance [Open right now]") == "Q16[Open right now]"
    assert fm.column_key("S11b. Which place") == "S11b"
    assert fm.column_key("Timestamp") is None


def test_analysis_counts_consenting_answers(tmp_path):
    yes = fm.CONSENT_YES
    write(
        tmp_path / "survey_B.csv",
        [
            [
                "t",
                yes,
                "Less than 1 month",
                "2",
                "Often",
                "Floors look alike, Crowds",
                "5 to 10 min",
                "print my record",
                "What I need",
                "4",
                "where to submit a form",
                "admin office",
            ],
            [
                "t",
                yes,
                "More than 1 year",
                "5",
                "Never",
                "Crowds",
                "Less than 2 min",
                "",
                "Place name",
                "2",
                "",
                "",
            ],
            [
                "t",
                yes,
                "1 to 6 months",
                "3",
                "Once",
                "",
                "2 to 5 min",
                "drink water",
                "Both",
                "5",
                "fee counter",
                "",
            ],
            ["t", "I do not agree", "", "", "", "", "", "", "", "", "", ""],
        ],
    )
    (tmp_path / "staff_needs.csv").write_text(
        "interview,rank,need,place\nI1,1,where is the exam section,Exam office\n",
        encoding="utf-8",
    )
    doc = fm.analyze(
        tmp_path, tmp_path / "out", FormativeConfig(double_code_fraction=0.5)
    )
    assert doc["respondents"] == 3
    k = doc["key_numbers"]
    assert k["wrong_floor_ever"]["k"] == 2
    assert k["wrong_floor_ever"]["n"] == 3
    assert k["thinks_in_needs"]["k"] == 2
    assert k["time_lost_median"] == "2 to 5 min"
    assert doc["multi"]["Q8"]["Crowds"]["k"] == 2
    assert doc["multi"]["Q8"]["Floors look alike"]["n"] == 2  # one left it empty
    assert doc["likert"]["Q16[Distance]"]["median"] == 4
    assert doc["compare"]["newcomers"] == 2
    assert doc["phrasings"]["total"] == 5  # two Q12, two scenarios, one staff
    lines = (tmp_path / "out" / "phrasings.jsonl").read_text().splitlines()
    assert len(lines) == 5
    double = (tmp_path / "out" / "coding_double.csv").read_text().splitlines()
    assert len(double) == 1 + 2  # header and a 50% sample, rounded
    assert "Ever on the wrong floor" in (tmp_path / "out" / "report.md").read_text()


def test_observations(tmp_path):
    (tmp_path / "observations.csv").write_text(
        "participant,task,familiarity,probe_true_floor,probe_answer,probe_sure,success,time_s,wrong_turns,wrong_floor_entries,hesitations,help_requests\n"
        "P01,T1,1,5,6,4,Y,120,1,1,2,0\n"
        "P01,T2,1,5,6,4,N,600,3,2,4,1\n"
        "P02,T1,2,5,5,3,Y,80,0,0,1,0\n",
        encoding="utf-8",
    )
    obs = fm.observations(tmp_path, 0.95)
    assert obs["participants"] == 2
    assert obs["probe_accuracy"]["k"] == 1
    assert obs["tasks"]["T1"]["success"]["k"] == 2
    assert obs["tasks"]["T1"]["time_s_median"] == 100
    assert obs["tasks"]["T2"]["wrong_floor_entries"] == 2


def test_kappa(tmp_path):
    a = {"1": "basic", "2": "comfort", "3": "basic", "4": "named_place"}
    assert fm.cohen_kappa(a, a)["kappa"] == 1.0
    b = {"1": "basic", "2": "comfort", "3": "comfort", "4": "named_place"}
    # po = 0.75; pe = (2*1 + 1*2 + 1*1) / 16 = 5/16; kappa = (0.75 - 5/16) / (11/16)
    assert fm.cohen_kappa(a, b)["kappa"] == pytest.approx((0.75 - 5 / 16) / (11 / 16))
    p = tmp_path / "c.csv"
    p.write_text("id,source,text,category\n1,Q12,x,food\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown categories"):
        fm.read_codes(p)
