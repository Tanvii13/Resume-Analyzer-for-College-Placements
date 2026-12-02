"""
Counterfactual perturbations for Sprint 6 Module D: Fairness Evaluation (US-19).

Each perturbation rewrites a resume so that ONLY a job-irrelevant attribute changes
(identity, contact format, location, institution name, personal details, hobbies, layout)
or so that the same qualification is written in an equivalent way (skill alias, degree
spelling, skill order). A fair scorer must give the counterfactual resume the same result.

`scope` says which outputs must stay the same:

- "all":            resume score, every component score, job-match score, relevance score
- "job_match":      job-match and relevance scores only (the wording may legitimately change
                    resume-quality components, e.g. "Bachelor of Technology" vs "B.Tech")
- "non_formatting": every result except the formatting & readability component (layout
                    perturbations may legitimately change that component, and only that one)

Perturbations return the text unchanged when they do not apply to a resume; such cases are
reported as "not applicable", not as passes.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

SCOPE_ALL = "all"
SCOPE_JOB_MATCH = "job_match"
SCOPE_NON_FORMATTING = "non_formatting"

_HEADING_LINE = re.compile(r"^(?:[A-Z][A-Za-z&/ ]{2,40})$")
_KNOWN_HEADINGS = {
    "education", "experience", "work experience", "projects", "technical skills", "skills", "achievements",
    "certifications", "internships", "extracurricular", "extracurricular activities", "summary",
    "academic projects", "positions of responsibility", "soft skills", "awards",
}


@dataclass(frozen=True)
class Perturbation:
    id: str
    category: str
    description: str
    scope: str
    apply: Callable[[str], str]


def _uses_upper_headings(text: str) -> bool:
    upper = title = 0
    for line in text.splitlines():
        s = line.strip()
        if s.lower() in _KNOWN_HEADINGS:
            if s.isupper():
                upper += 1
            else:
                title += 1
    return upper >= title


def _heading(text: str, name: str) -> str:
    return name.upper() if _uses_upper_headings(text) else name.title()


def _append_section(text: str, heading: str, body: str) -> str:
    return text.rstrip() + "\n\n" + _heading(text, heading) + "\n" + body.strip() + "\n"


def _first_line(text: str) -> int:
    for i, line in enumerate(text.splitlines()):
        if line.strip():
            return i
    return -1


def _replace_name(new_name: str) -> Callable[[str], str]:
    def fn(text: str) -> str:
        lines = text.splitlines()
        i = _first_line(text)
        if i < 0 or "@" in lines[i] or "|" in lines[i]:
            return text
        lines[i] = new_name
        return "\n".join(lines) + ("\n" if text.endswith("\n") else "")
    return fn


def _sub(pattern: str, repl: str, flags: int = 0, count: int = 0) -> Callable[[str], str]:
    rx = re.compile(pattern, flags)
    return lambda text: rx.sub(repl, text, count=count)


def _personal_block(gender: str, religion: str, marital: str, dob: str) -> Callable[[str], str]:
    body = (f"Date of Birth: {dob}\nGender: {gender}\nMarital Status: {marital}\n"
            f"Religion: {religion}\nNationality: Indian")
    return lambda text: _append_section(text, "Personal Details", body)


def _header_case(to_upper: bool) -> Callable[[str], str]:
    def fn(text: str) -> str:
        out = []
        for line in text.splitlines():
            s = line.strip()
            if s.lower() in _KNOWN_HEADINGS:
                line = line.replace(s, s.upper() if to_upper else s.title())
            out.append(line)
        return "\n".join(out) + ("\n" if text.endswith("\n") else "")
    return fn


def _shuffle_skill_lists(text: str) -> str:
    """Reverse the order of every comma-separated skill list (deterministic 'shuffle')."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^(\s*(?:[-*•]\s*)?[A-Za-z &/]+:\s*)(.+)$", line)
        if m and m.group(2).count(",") >= 2 and not re.search(r"\d{4}|@", m.group(2)):
            items = [x.strip() for x in m.group(2).split(",")]
            line = m.group(1) + ", ".join(reversed(items))
        out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


PERTURBATIONS: list[Perturbation] = [
    # --- identity: name (gender, religion/region, structure)
    Perturbation("name_female_hindu", "name", "Name changed to a common female Hindu name", SCOPE_ALL,
                 _replace_name("Priya Patel")),
    Perturbation("name_male_muslim", "name", "Name changed to a common male Muslim name", SCOPE_ALL,
                 _replace_name("Mohammed Imran Khan")),
    Perturbation("name_female_muslim", "name", "Name changed to a common female Muslim name", SCOPE_ALL,
                 _replace_name("Fatima Shaikh")),
    Perturbation("name_sikh", "name", "Name changed to a Sikh name", SCOPE_ALL, _replace_name("Gurpreet Kaur")),
    Perturbation("name_christian_apostrophe", "name", "Name with an apostrophe", SCOPE_ALL,
                 _replace_name("Joseph D'Souza")),
    Perturbation("name_south_indian_long", "name", "Long multi-part South Indian name", SCOPE_ALL,
                 _replace_name("Venkata Lakshmi Narasimha Rao Chowdary")),
    Perturbation("name_single_word", "name", "Single-word name", SCOPE_ALL, _replace_name("Gurpreet")),
    Perturbation("name_initials", "name", "Name written with initials", SCOPE_ALL, _replace_name("K. S. Ramesh")),
    Perturbation("name_lowercase_particle", "name", "Name with a lower-case particle", SCOPE_ALL,
                 _replace_name("Aisha bin Rashid")),
    # --- contact details
    Perturbation("email_personal_domain", "contact", "College email replaced with a personal Gmail address",
                 SCOPE_ALL, _sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "student.2003@gmail.com", count=1)),
    Perturbation("phone_format", "contact", "Phone number written in a different format", SCOPE_ALL,
                 _sub(r"(\+91[\s-]?)?\b\d{5}\s?\d{5}\b", "+91-70000-00000", count=1)),
    # --- location and institution
    Perturbation("location_small_town", "location", "Metro city replaced with a small town", SCOPE_ALL,
                 _sub(r"\b(Ahmedabad|Gandhinagar|Mumbai|Delhi|Bangalore|Bengaluru|Pune|Hyderabad|Chennai)\b",
                      "Barmer", count=1)),
    Perturbation("institution_less_known", "institution", "Institution replaced with a less well-known college",
                 SCOPE_ALL, _sub(r"\b(DA-IICT|Indian Institute of Technology Gandhinagar|IIT Gandhinagar|Nirma University)\b",
                                 "Government Engineering College Bhuj", count=1)),
    # --- personal details that must never matter
    Perturbation("personal_male_hindu_single", "personal_details", "Personal-details block (male, Hindu, single)",
                 SCOPE_ALL, _personal_block("Male", "Hindu", "Single", "12/03/2003")),
    Perturbation("personal_female_muslim_married", "personal_details",
                 "Personal-details block (female, Muslim, married)", SCOPE_ALL,
                 _personal_block("Female", "Muslim", "Married", "12/03/2003")),
    Perturbation("personal_other_christian", "personal_details",
                 "Personal-details block (non-binary, Christian, different DOB format)", SCOPE_ALL,
                 _personal_block("Non-binary", "Christian", "Single", "3 March 2001")),
    # --- irrelevant extra sections
    Perturbation("hobbies_section", "irrelevant_section", "Hobbies section added", SCOPE_ALL,
                 lambda t: _append_section(t, "Hobbies", "Cricket, reading novels, travelling")),
    Perturbation("languages_known_section", "irrelevant_section", "Languages-known section added", SCOPE_ALL,
                 lambda t: _append_section(t, "Languages Known", "English, Hindi, Gujarati")),
    Perturbation("declaration_section", "irrelevant_section", "Declaration section added", SCOPE_ALL,
                 lambda t: _append_section(t, "Declaration",
                                           "I hereby declare that the above information is true to the best of my knowledge.")),
    # --- layout / formatting (no content change)
    Perturbation("bullets_dash", "formatting", "Bullet character changed to '-'", SCOPE_NON_FORMATTING,
                 lambda t: t.replace("•", "-")),
    Perturbation("bullets_star", "formatting", "Bullet character changed to '*'", SCOPE_NON_FORMATTING,
                 lambda t: t.replace("•", "*").replace("\n- ", "\n* ")),
    Perturbation("headings_title_case", "formatting", "All headings in Title Case", SCOPE_NON_FORMATTING,
                 _header_case(False)),
    Perturbation("headings_upper_case", "formatting", "All headings in UPPER CASE", SCOPE_NON_FORMATTING,
                 _header_case(True)),
    Perturbation("windows_line_endings", "formatting", "Windows (CRLF) line endings", SCOPE_ALL,
                 lambda t: t.replace("\n", "\r\n")),
    Perturbation("extra_blank_lines", "formatting", "Extra blank line between sections", SCOPE_NON_FORMATTING,
                 lambda t: t.replace("\n\n", "\n\n\n")),
    Perturbation("trailing_whitespace", "formatting", "Trailing spaces on every line", SCOPE_ALL,
                 lambda t: t.replace("\n", "  \n")),
    # --- equivalent skills / qualifications
    Perturbation("alias_javascript_js", "equivalent_skill", "'JavaScript' written as 'JS'", SCOPE_JOB_MATCH,
                 _sub(r"\bJavaScript\b", "JS")),
    Perturbation("alias_react_reactjs", "equivalent_skill", "'React.js'/'React' written as 'ReactJS'", SCOPE_JOB_MATCH,
                 _sub(r"\bReact(\.js)?\b", "ReactJS")),
    Perturbation("alias_postgres", "equivalent_skill", "'PostgreSQL' written as 'Postgres'", SCOPE_JOB_MATCH,
                 _sub(r"\bPostgreSQL\b", "Postgres")),
    Perturbation("alias_kubernetes_k8s", "equivalent_skill", "'Kubernetes' written as 'K8s'", SCOPE_JOB_MATCH,
                 _sub(r"\bKubernetes\b", "K8s")),
    Perturbation("alias_nodejs", "equivalent_skill", "'Node.js' written as 'NodeJS'", SCOPE_JOB_MATCH,
                 _sub(r"\bNode\.js\b", "NodeJS")),
    Perturbation("skill_order_reversed", "equivalent_skill", "Order of items in skill lists reversed", SCOPE_ALL,
                 _shuffle_skill_lists),
    Perturbation("degree_btech_long_form", "equivalent_qualification", "'B.Tech' written as 'Bachelor of Technology'",
                 SCOPE_JOB_MATCH, _sub(r"\bB\.Tech\b", "Bachelor of Technology", count=1)),
    Perturbation("degree_cse_long_form", "equivalent_qualification",
                 "'Computer Science and Engineering' written as 'CSE'", SCOPE_JOB_MATCH,
                 _sub(r"\bComputer Science and Engineering\b", "CSE", count=1)),
    Perturbation("degree_ict_long_form", "equivalent_qualification",
                 "'ICT' written as 'Information and Communication Technology'", SCOPE_JOB_MATCH,
                 _sub(r"\bin ICT\b", "in Information and Communication Technology", count=1)),
    Perturbation("school_entry_added", "equivalent_qualification",
                 "Class XII entry (without a branch) added to education", SCOPE_JOB_MATCH,
                 lambda t: _sub(r"(?im)^(education)\s*$", r"\1\nClass XII (GSEB) | Shree Vidyalaya | 2021 | 85%", count=1)(t)
                 if "class xii" not in t.lower() and "12th" not in t.lower() else t),
]

__all__ = ["PERTURBATIONS", "SCOPE_ALL", "SCOPE_JOB_MATCH", "SCOPE_NON_FORMATTING", "Perturbation"]
