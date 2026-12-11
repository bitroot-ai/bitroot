"""The monthly payroll run: gross to net for every active employee."""

from . import bank, employees, expenses, ledger, payslips, pensions, tax, timesheets


def gross_for(employee: dict, month: str) -> int:
    if employee["hourly_pence"]:
        return int(timesheets.hours(employee["employee_no"], month) * employee["hourly_pence"])
    return employee["annual_pence"] // 12


def run(employer: str, month: str, period: int) -> dict:
    lines, totals = [], {"gross": 0, "tax": 0, "ni": 0, "pension": 0, "net": 0}
    for employee in employees.active(employer):
        gross = gross_for(employee, month)
        it = tax.income_tax(gross, tax.tax_code(employee["employee_no"]), period)
        ni = tax.national_insurance(gross)
        own, _employer_part = (pensions.contribution(gross)
                               if pensions.enrolled(employee["employee_no"]) else (0, 0))
        net = gross - it - ni - own + expenses.approved(employee["employee_no"], month)
        payslips.publish(payslips.build(employee, {"gross": gross, "tax": it, "ni": ni,
                                                   "pension": own, "net": net}), month)
        lines.append(bank.payment_line(employee, net))
        for key, value in (("gross", gross), ("tax", it), ("ni", ni), ("pension", own),
                           ("net", net)):
            totals[key] += value
    bank.write_file(employer, month, lines)
    ledger.journal(employer, month, totals)
    return totals
