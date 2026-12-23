from decimal import Decimal

from django.core.paginator import Paginator
from django.shortcuts import render

from ..exports import excel


def register(request, ctx):
    page = ctx["page"]
    if "rows" in ctx:
        q = request.GET.get("q", "").strip()
        rows = [
            (
                r,
                ctx["links"].get(r[0]),
                ctx["edit_ids"][i] if ctx.get("edit_ids") else None,
                ctx["statement_ids"][i] if ctx.get("statement_ids") else None,
            )
            for i, r in enumerate(ctx["rows"])
            if q.casefold() in str(r).casefold()
        ]
        sort = request.GET.get("sort", "")
        if (
            sort.lstrip("-").isdigit()
            and len(sort) < 4
            and int(sort.lstrip("-")) < len(ctx["headers"])
        ):

            def sort_key(row):
                value = row[0][int(sort.lstrip("-"))]
                return (
                    (0, value)
                    if isinstance(value, (int, float, Decimal))
                    else (1, str(value or "").casefold())
                )

            rows.sort(key=sort_key, reverse=sort.startswith("-"))
        if request.GET.get("export"):
            return excel(page, ctx["headers"], [r[0] for r in rows])
        size = request.GET.get("size", "25")
        ctx["size"] = size if size in ("10", "25", "50", "100") else "25"
        ctx["results"] = Paginator(rows, int(ctx["size"])).get_page(
            request.GET.get("p")
        )
        ctx["q"] = q
    return render(request, "workspace.html", ctx)
