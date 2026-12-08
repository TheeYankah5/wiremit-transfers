"""The Reports page: runs the three queries in db/queries.sql and shows the results."""
import re

from django.conf import settings
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.shortcuts import render

_QUERY = re.compile(r"^-- name: (?P<name>\w+)\n-- title: (?P<title>.+)\n(?P<sql>(?:.|\n)+?;)", re.MULTILINE)


def load_queries() -> list[dict]:
    return [match.groupdict() for match in _QUERY.finditer(settings.QUERIES_FILE.read_text())]


def reports(request):
    if not request.user.has_perm("ops.view_transfer"):
        raise PermissionDenied
    results = []
    for query in load_queries():
        with connection.cursor() as cursor:
            cursor.execute(query["sql"])
            columns = [column.name.replace("_", " ").capitalize() for column in cursor.description]
            results.append({**query, "columns": columns, "rows": cursor.fetchall()})
    return render(request, "ops/reports.html", {**admin.site.each_context(request), "title": "Reports", "reports": results})
