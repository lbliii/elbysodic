"""Private member receipts and independent review of scene posts."""

from dataclasses import dataclass

from chirp.contracts import FormContract, contract
from chirp.errors import HTTPError
from chirp.http.request import Request
from chirp.http.response import Redirect
from chirp.templating.returns import Page

from elbysodic.services import reports
from elbysodic.web.state import get_services
from elbysodic.web.tenant import request_scoped_path

TEMPLATE = "notifications/reports/page.html"


@dataclass(frozen=True, slots=True)
class ReportForm:
    post_id: str = ""
    concern: str = ""
    case_id: str = ""
    note: str = ""
    decision: str = ""
    confirm: str = ""


def _id(raw: str) -> int:
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 18:
        raise LookupError
    return int(raw)


def _render(request: Request, *, error: str = "", form: ReportForm | None = None) -> Page:
    services = get_services(request)
    post_id = form.post_id if form else str(request.query.get("post") or "")
    try:
        source = reports.preview(services, _id(post_id)) if post_id else None
        inbox = reports.inbox(services) if not source else None
    except (PermissionError, LookupError) as exc:
        raise HTTPError(status=404, detail="This report is unavailable.") from exc
    return Page.mounted(
        TEMPLATE,
        current_path=request.url,
        viewer=services.viewer(),
        source=source,
        post_id=post_id,
        box=inbox,
        error=error,
        form=form or ReportForm(),
    )


def get(request: Request) -> Page:
    return _render(request)


@contract(form=FormContract(ReportForm, TEMPLATE))
async def post(request: Request, form: ReportForm) -> Page | Redirect:
    services = get_services(request)
    try:
        if form.post_id and not form.case_id:
            reports.file_report(services, _id(form.post_id), form.concern)
        elif form.case_id and not form.post_id:
            reports.decide(
                services,
                _id(form.case_id),
                form.decision,
                form.note,
                confirmed=form.confirm == "yes",
            )
        else:
            raise HTTPError(status=400, detail="Choose one report.")
    except (PermissionError, LookupError) as exc:
        raise HTTPError(status=404, detail="This report is unavailable.") from exc
    except ValueError as exc:
        return _render(request, error=str(exc), form=form)
    return Redirect(request_scoped_path(request, "/notifications/reports"), status=303)
