"""HTTP API for employers' admins and the employee app."""

from . import employees, payroll_run, payslips


def handle_employee(request: dict) -> dict:
    person = employees.get(request["employee_no"])
    return {"employee_no": person["employee_no"], "name": person["name"]}


def handle_run(request: dict) -> dict:
    return payroll_run.run(request["employer"], request["month"], request["period"])


def handle_payslip(request: dict) -> dict:
    return payslips.build(employees.get(request["employee_no"]), {})
