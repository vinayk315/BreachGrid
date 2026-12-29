"""Reads a list of devices from CSV text."""

import csv
import io
from dataclasses import dataclass
from ipaddress import ip_address

KINDS = ("workstation", "server", "network", "printer", "camera", "iot")
COLUMNS = {"hostname", "kind", "ip", "criticality", "owner", "floor", "room"}
MAX_ROWS = 5000


@dataclass(frozen=True)
class DeviceRow:
    line: int
    hostname: str
    kind: str
    ip: str | None
    criticality: int
    owner: str | None
    floor: str
    room: str


@dataclass(frozen=True)
class RowProblem:
    line: int
    problem: str


def hostname_problem(hostname: str) -> str | None:
    if not 1 <= len(hostname) <= 253:
        return "hostname must have 1 to 253 characters"
    if any(character.isspace() or not character.isprintable() for character in hostname):
        return "hostname must not contain spaces"
    return None


def read_devices(text: str) -> tuple[list[DeviceRow], list[RowProblem]]:
    lines = text.lstrip("\ufeff")
    first = lines.partition("\n")[0]
    # Excel uses semicolons in countries where the comma is the decimal sign.
    reader = csv.DictReader(
        io.StringIO(lines, newline=""), delimiter=";" if ";" in first else ",", restkey=""
    )
    names = [(name or "").strip().lower() for name in reader.fieldnames or []]
    if missing := {"hostname", "kind"} - set(names):
        return [], [RowProblem(1, f"missing column: {', '.join(sorted(missing))}")]
    if unknown := set(names) - COLUMNS:
        return [], [RowProblem(1, f"unknown column: {', '.join(sorted(unknown)) or 'without a name'}")]
    if len(names) != len(set(names)):
        return [], [RowProblem(1, "a column appears twice")]
    reader.fieldnames = names

    rows: list[DeviceRow] = []
    problems: list[RowProblem] = []
    seen: dict[str, int] = {}
    try:
        for values in reader:
            line = reader.line_num
            if len(rows) + len(problems) >= MAX_ROWS:
                problems.append(RowProblem(line, f"more than {MAX_ROWS} devices in one file"))
                break
            if "" in values:
                problems.append(RowProblem(line, "more values than columns"))
                continue
            row, problem = _read_row(line, {name: (value or "").strip() for name, value in values.items()})
            for key in (row.hostname.lower(), row.ip or ""):
                if key and not problem and key in seen:
                    problem = f"{key} is already on line {seen[key]}"
                elif key:
                    seen[key] = line
            if problem:
                problems.append(RowProblem(line, problem))
            else:
                rows.append(row)
    except csv.Error as error:
        problems.append(RowProblem(reader.line_num, str(error)))
    if not rows and not problems:
        problems.append(RowProblem(1, "there are no devices in this file"))
    return rows, problems


def _read_row(line: int, values: dict[str, str]) -> tuple[DeviceRow, str | None]:
    hostname, kind = values["hostname"], values["kind"].lower()
    problem = hostname_problem(hostname)
    ip: str | None = None
    if values.get("ip"):
        try:
            ip = str(ip_address(values["ip"]))
        except ValueError:
            problem = problem or f"{values['ip']!r} is not an IP address"
    criticality = values.get("criticality") or "2"
    if criticality not in {"1", "2", "3", "4"}:
        problem = problem or "criticality must be 1, 2, 3 or 4"
        criticality = "2"
    if kind not in KINDS:
        problem = problem or f"kind must be one of: {', '.join(KINDS)}"
    owner = values.get("owner") or None
    if owner and len(owner) > 80:
        problem = problem or "owner must have at most 80 characters"
    floor, room = values.get("floor", ""), values.get("room", "")
    if floor and not room:
        problem = problem or "a floor also needs a room"
    return DeviceRow(line, hostname, kind, ip, int(criticality), owner, floor, room), problem
