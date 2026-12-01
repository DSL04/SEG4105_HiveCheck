"""Presentation layer: authentication, dashboard, API and downloads."""
import hmac
import secrets
from datetime import datetime, timedelta
from io import BytesIO

from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from src.core.auth import verify_password
from src.core.reports import csv_report, history_csv_report, pdf_report
from src.core.strength import meets_contract, status

bp = Blueprint("ui", __name__, template_folder="templates",
               static_folder="static", static_url_path="/assets")


def repo():
    return current_app.config["REPO"]  # Use the application's repository.


@bp.before_request
def authorize():
    if request.endpoint in ("ui.health", "ui.static"):
        return  # Keep health checks and styles public.
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)  # Protect form submissions.
    if request.method == "POST":
        token = request.form.get("csrf_token", "")
        if not hmac.compare_digest(token.encode(), session["csrf_token"].encode()):
            abort(400)
    g.user = repo().get_user(session.get("user_id"))  # Resolve the session account.
    if request.endpoint == "ui.login":
        return
    if g.user is None:
        if request.endpoint == "ui.api_hives":
            return jsonify(error="Authentication required"), 401
        return redirect(url_for("ui.login"))


def owner_id():
    # Only the grower can read hives belonging to all beekeepers.
    return None if g.user["role"] == "grower" else g.user["id"]


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("ui.dashboard"))
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        user = repo().find_user(username)
        if user and verify_password(password, user["password_hash"]):
            session.clear()  # Replace the previous session after authentication.
            session["user_id"] = user["id"]
            return redirect(url_for("ui.dashboard"))
        error = "Invalid username or password."
    return render_template("login.html", error=error)


@bp.post("/logout")
def logout():
    session.clear()  # Remove the authenticated account from the session.
    return redirect(url_for("ui.login"))


def hive_summaries():
    # Convert the repository rows to the dashboard and API format.
    hives = [dict(row) for row in repo().latest_per_hive(owner_id())]
    for hive in hives:
        hive["meets_contract"] = meets_contract(hive["frames"])
        hive["status"] = status(hive["frames"])
    return hives


@bp.route("/")
def dashboard():
    hives = hive_summaries()
    passing = sum(hive["meets_contract"] for hive in hives)
    query = request.args.get("q", "").strip().lower()
    selected = request.args.get("status", "all")
    # Filter the authorized results without changing the overall totals.
    visible = [hive for hive in hives
               if (query in hive["hive_id"].lower() or query in hive["beekeeper"].lower())
               and (selected not in ("OK", "ALERT") or hive["status"] == selected)]
    # Sort the entire filtered set before selecting a page. Hive ID breaks ties.
    sort_options = {
        "hive_asc": ("hive_id", False), "hive_desc": ("hive_id", True),
        "frames_asc": ("frames", False), "frames_desc": ("frames", True),
        "newest": ("taken_at", True), "oldest": ("taken_at", False),
    }
    sort = request.args.get("sort", "hive_asc")
    if sort not in sort_options:
        sort = "hive_asc"
    field, descending = sort_options[sort]
    visible.sort(key=lambda hive: hive["hive_id"])
    visible.sort(key=lambda hive: hive[field], reverse=descending)
    # Paginate after authorization and filtering; exports retain the full dataset.
    per_page = request.args.get("per_page", default=25, type=int)
    if per_page not in (25, 50, 100):
        per_page = 25
    matched = len(visible)
    pages = max(1, (matched + per_page - 1) // per_page)
    page = min(max(request.args.get("page", default=1, type=int), 1), pages)
    start = (page - 1) * per_page
    return render_template("dashboard.html", hives=visible[start:start + per_page],
                           total=len(hives), passing=passing, query=query,
                           selected=selected, sort=sort, page=page, pages=pages,
                           per_page=per_page, matched=matched,
                           first=start + 1 if matched else 0,
                           last=min(start + per_page, matched))


def hive_history_window(hive_id):
    """Apply ownership first and measure a window from the latest simulated reading."""
    history = repo().history(hive_id, owner_id())
    if not history:
        abort(404)  # Do not disclose whether another beekeeper owns the hive.
    window = request.args.get("range", "all")
    if window not in ("all", "24h", "3d"):
        window = "all"
    if window != "all":
        hours = 24 if window == "24h" else 72
        cutoff = datetime.fromisoformat(history[-1]["taken_at"]) - timedelta(hours=hours)
        history = [row for row in history if datetime.fromisoformat(row["taken_at"]) >= cutoff]
    return history, window


@bp.route("/hives/<hive_id>")
def hive_detail(hive_id):
    history, window = hive_history_window(hive_id)
    latest = history[-1]
    # Plot the selected strength readings on a fixed 0-20 frame scale.
    first_time = datetime.fromisoformat(history[0]["taken_at"])
    duration = max((datetime.fromisoformat(latest["taken_at"]) - first_time).total_seconds(), 1)
    points = " ".join(
        f"{40 + (datetime.fromisoformat(row['taken_at']) - first_time).total_seconds() * 680 / duration:.1f},"
        f"{180 - row['frames'] * 8:.1f}" for row in history)
    return render_template("hive.html", latest=latest, first=history[0],
                           points=points, history=list(reversed(history[-12:])),
                           status=status(latest["frames"]), window=window,
                           reading_count=len(history))


@bp.get("/hives/<hive_id>/history.csv")
def download_hive_history(hive_id):
    history, window = hive_history_window(hive_id)
    data = history_csv_report(history).encode("utf-8")
    return send_file(BytesIO(data), mimetype="text/csv", as_attachment=True,
                     download_name=f"hivecheck-{hive_id}-history-{window}.csv")


@bp.post("/simulate")
def simulate():
    if g.user["role"] != "grower":
        abort(403)  # Only the grower can advance the demonstration clock.
    repo().advance_simulation()
    return redirect(url_for("ui.dashboard"))


@bp.get("/reports/<file_type>")
def download_report(file_type):
    hives = hive_summaries()  # Apply the same access rules as the dashboard.
    if file_type == "csv":
        data = csv_report(hives).encode("utf-8")
        mime = "text/csv"
    elif file_type == "pdf":
        data = pdf_report(hives)
        mime = "application/pdf"
    else:
        abort(404)
    return send_file(BytesIO(data), mimetype=mime, as_attachment=True,
                     download_name=f"hivecheck-compliance.{file_type}")


@bp.route("/api/hives")
def api_hives():
    return jsonify(hive_summaries())  # Return only hives visible to the account.


@bp.route("/health")
def health():
    return jsonify(status="ok")
