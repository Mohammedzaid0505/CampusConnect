import os
from uuid import UUID, uuid4

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from postgrest import APIError
from supabase import Client, create_client

load_dotenv()

app = Flask(__name__)

supabase_url = os.environ.get("SUPABASE_URL")
supabase_key = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
if not supabase_url or not supabase_key:
    raise RuntimeError("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be configured")

supabase: Client = create_client(supabase_url, supabase_key)


@app.after_request
def enable_open_cors(response):
    # This API intentionally allows browser requests from any origin.
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


def error_response(message, status):
    return jsonify({"error": message}), status


def valid_uuid(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


@app.get("/")
def index():
    return jsonify({"service": "CampusConnect API", "endpoints": [
        "GET /api/events",
        "GET /api/events/<id>",
        "POST /api/registrations",
        "GET /api/me/registrations?user_id=<uuid>",
        "GET /api/events/<id>/registrations",
    ]})


@app.get("/api/events")
def list_events():
    try:
        result = supabase.table("events").select("*").execute()
        return jsonify(result.data), 200
    except APIError as error:
        app.logger.exception("Could not load events")
        return error_response("Could not load events", 500)


@app.get("/api/events/<event_id>")
def get_event(event_id):
    event_id = valid_uuid(event_id)
    if not event_id:
        return error_response("event id must be a valid UUID", 400)
    try:
        result = (supabase.table("events").select("*")
                  .eq("id", event_id).maybe_single().execute())
        if not result.data:
            return error_response("Event not found", 404)
        return jsonify(result.data), 200
    except APIError:
        app.logger.exception("Could not load event")
        return error_response("Could not load event", 500)


@app.post("/api/registrations")
def create_registration():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error_response("Request body must be a JSON object", 400)

    user_id = valid_uuid(payload.get("user_id"))
    event_id = valid_uuid(payload.get("event_id"))
    if not user_id or not event_id:
        return error_response("user_id and event_id must be valid UUIDs", 400)

    try:
        event_result = (supabase.table("events").select("id,capacity,status")
                        .eq("id", event_id).maybe_single().execute())
        event = event_result.data
        if not event:
            return error_response("Event not found", 404)
        if event.get("status") and event["status"].lower() in ("closed", "cancelled", "canceled", "completed"):
            return error_response("Event is not open for registration", 409)

        existing = (supabase.table("registrations").select("id")
                    .eq("user_id", user_id).eq("event_id", event_id)
                    .limit(1).execute())
        if existing.data:
            return error_response("User is already registered for this event", 409)

        capacity = event.get("capacity")
        if capacity is not None:
            registrations = (supabase.table("registrations").select("id", count="exact")
                             .eq("event_id", event_id).execute())
            if (registrations.count or 0) >= capacity:
                return error_response("Event is at capacity", 409)

        registration = {
            "id": str(uuid4()),
            "user_id": user_id,
            "event_id": event_id,
        }
        result = supabase.table("registrations").insert(registration).execute()
        return jsonify(result.data[0]), 201
    except APIError as error:
        # A database unique constraint on (user_id, event_id) is recommended to
        # protect against simultaneous duplicate requests.
        app.logger.exception("Could not create registration")
        code = getattr(error, "code", None)
        if code == "23505":
            return error_response("User is already registered for this event", 409)
        return error_response("Could not create registration", 500)


@app.get("/api/me/registrations")
def list_user_registrations():
    # With authentication intentionally disabled, the client supplies user_id.
    user_id = valid_uuid(request.args.get("user_id"))
    if not user_id:
        return error_response("user_id query parameter must be a valid UUID", 400)
    try:
        result = (supabase.table("registrations").select("*")
                  .eq("user_id", user_id).execute())
        return jsonify(result.data), 200
    except APIError:
        app.logger.exception("Could not load user registrations")
        return error_response("Could not load registrations", 500)


@app.get("/api/events/<event_id>/registrations")
def list_event_registrations(event_id):
    # This list is public because the requested API has no authentication or
    # authorization. The schema has no way to establish the caller's identity.
    event_id = valid_uuid(event_id)
    if not event_id:
        return error_response("event id must be a valid UUID", 400)
    try:
        result = (supabase.table("registrations").select("*")
                  .eq("event_id", event_id).execute())
        registrations = result.data or []
        user_ids = list({row["user_id"] for row in registrations if row.get("user_id")})
        users_by_id = {}
        if user_ids:
            users = (supabase.table("users").select("id,email")
                     .in_("id", user_ids).execute())
            users_by_id = {user["id"]: user for user in (users.data or [])}
        attendees = [
            {**row, "user": users_by_id.get(row.get("user_id"))}
            for row in registrations
        ]
        return jsonify(attendees), 200
    except APIError:
        app.logger.exception("Could not load event registrations")
        return error_response("Could not load event registrations", 500)


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true")
