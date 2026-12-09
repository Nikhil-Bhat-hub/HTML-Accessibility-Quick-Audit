"""Browser interface for the HTML accessibility audit."""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from audit import DEFAULT_PENALTIES, audit_html, count_findings, score_for


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
MAX_FILES = 20


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    report = None

    if request.method == "POST":
        uploads = [file for file in request.files.getlist("files") if file and file.filename]
        if not uploads:
            error = "Choose at least one HTML file to audit."
        elif len(uploads) > MAX_FILES:
            error = f"Upload no more than {MAX_FILES} files at a time."
        else:
            invalid_files = [
                file.filename
                for file in uploads
                if not file.filename.lower().endswith((".html", ".htm"))
            ]
            if invalid_files:
                error = "Only .html and .htm files are accepted."
            else:
                pages = []
                for file in uploads:
                    source = file.read().decode("utf-8-sig", errors="replace")
                    pages.append(audit_html(file.filename, source, DEFAULT_PENALTIES))

                counts = count_findings([issue for page in pages for issue in page["issues"]])
                report = {
                    "pages": pages,
                    "overall": {
                        "score": score_for(counts, DEFAULT_PENALTIES),
                        "pages_audited": len(pages),
                        "counts": counts,
                    },
                    "penalties": DEFAULT_PENALTIES,
                }

    return render_template("index.html", error=error, report=report, max_files=MAX_FILES)


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(_error):
    return (
        render_template(
            "index.html",
            error="The combined upload is larger than 8 MB. Choose smaller files and try again.",
            report=None,
            max_files=MAX_FILES,
        ),
        413,
    )
